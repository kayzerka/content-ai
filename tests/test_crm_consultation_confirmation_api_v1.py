import os
import sqlite3
import unittest
from unittest.mock import patch

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from crm_consultation_booking_v1 import reserve
from crm_consultation_confirmation_api_v1 import create_confirmation_router


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row

        def auth():
            raise HTTPException(401, "unauthorized")

        self.auth = auth
        self.app = FastAPI()
        self.app.include_router(create_confirmation_router(
            admin_auth=auth,
            db_connect=lambda: self.db,
            google_service_factory=lambda: self.calls.append("google"),
        ))
        self.client = TestClient(self.app)
        self.path = "/api/crm/consultations/booking-1/confirm"

    def tearDown(self):
        self.db.close()

    def test_requires_auth_even_if_live_disabled(self):
        with patch.dict(os.environ, {"CRM_GOOGLE_CALENDAR_LIVE_ENABLED": "0"}):
            result = self.client.post(self.path, json={"owner_approved": True})
        self.assertEqual(result.status_code, 401)
        self.assertEqual(self.calls, [])

    def test_live_disabled_with_owner_auth(self):
        self.app.dependency_overrides[self.auth] = lambda: True
        with patch.dict(os.environ, {"CRM_GOOGLE_CALENDAR_LIVE_ENABLED": "0"}):
            result = self.client.post(self.path, json={"owner_approved": True})
        self.assertEqual(result.status_code, 403)
        self.assertEqual(self.calls, [])

    def test_explicit_approval_required(self):
        self.app.dependency_overrides[self.auth] = lambda: True
        with patch.dict(os.environ, {"CRM_GOOGLE_CALENDAR_LIVE_ENABLED": "1", "CRM_GOOGLE_CALENDAR_ID": "primary"}):
            result = self.client.post(self.path, json={})
        self.assertEqual(result.status_code, 403)
        self.assertEqual(self.calls, [])

    def test_calendar_id_required(self):
        self.app.dependency_overrides[self.auth] = lambda: True
        with patch.dict(os.environ, {"CRM_GOOGLE_CALENDAR_LIVE_ENABLED": "1", "CRM_GOOGLE_CALENDAR_ID": ""}):
            result = self.client.post(self.path, json={"owner_approved": True})
        self.assertEqual(result.status_code, 503)
        self.assertEqual(self.calls, [])

    def test_missing_booking_never_calls_google(self):
        self.app.dependency_overrides[self.auth] = lambda: True
        with patch.dict(os.environ, {"CRM_GOOGLE_CALENDAR_LIVE_ENABLED": "1", "CRM_GOOGLE_CALENDAR_ID": "primary"}):
            result = self.client.post(self.path, json={"owner_approved": True})
        self.assertEqual(result.status_code, 409)
        self.assertEqual(result.json()["detail"], "booking_not_found")
        self.assertEqual(self.calls, [])

    def test_rejects_unknown_payload_fields(self):
        self.app.dependency_overrides[self.auth] = lambda: True
        with patch.dict(os.environ, {"CRM_GOOGLE_CALENDAR_LIVE_ENABLED": "1", "CRM_GOOGLE_CALENDAR_ID": "primary"}):
            result = self.client.post(self.path, json={"owner_approved": True, "unexpected": 1})
        self.assertEqual(result.status_code, 422)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
