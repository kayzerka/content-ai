import unittest

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient

from crm_consultation_confirmation_registration_v1 import register_confirmation_routes


class RegistrationTests(unittest.TestCase):
    def test_route_registered_once_under_existing_crm_prefix(self):
        def auth():
            raise HTTPException(401, "unauthorized")

        def db():
            raise AssertionError("must not connect to DB")

        router = APIRouter(prefix="/api/crm")
        register_confirmation_routes(router, admin_auth=auth, db_connect=db)
        app = FastAPI()
        app.include_router(router)
        matches = [r for r in router.routes if getattr(r, "path", None) ==
                   "/api/crm/consultations/{booking_id}/confirm"]
        self.assertEqual(len(matches), 1)
        self.assertIn("POST", matches[0].methods)
        result = TestClient(app).post(
            "/api/crm/consultations/anything/confirm",
            json={"owner_approved": True},
        )
        self.assertEqual(result.status_code, 401)

    def test_registration_rejects_duplicate(self):
        router = APIRouter(prefix="/api/crm")
        register_confirmation_routes(router, admin_auth=lambda: None, db_connect=lambda: None)
        with self.assertRaisesRegex(RuntimeError, "already_registered"):
            register_confirmation_routes(router, admin_auth=lambda: None, db_connect=lambda: None)

    def test_does_not_duplicate_prefix(self):
        router = APIRouter(prefix="/api/crm")
        register_confirmation_routes(
            router, admin_auth=lambda: None,
            db_connect=lambda: None,
        )
        self.assertFalse(any(
            "/api/crm/api/crm" in getattr(route, "path", "") for route in router.routes
        ))
        self.assertEqual(
            [getattr(route, "path", None) for route in router.routes],
            ["/api/crm/consultations/{booking_id}/confirm"],
        )


if __name__ == "__main__":
    unittest.main()
