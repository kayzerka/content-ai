import sqlite3
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from crm_consultation_booking_v1 import BookingError, reserve, cancel
from crm_google_calendar_confirmation_v1 import confirm_google_booking, event_id_for_booking


class HTTPStatus(Exception):
    def __init__(self, status):
        self.resp = type("Response", (), {"status": status})()


class Operation:
    def __init__(self, callback):
        self.callback = callback

    def execute(self):
        return self.callback()


class FakeCalendar:
    def __init__(self):
        self.items = {}
        self.busy = False
        self.fail_insert = False
        self.fail_lookup = False
        self.insert_count = 0
        self.last_payload = None

    def events(self):
        return self

    def get(self, *, calendarId, eventId):
        def operation():
            if self.fail_lookup:
                raise HTTPStatus(403)
            if eventId not in self.items:
                raise HTTPStatus(404)
            return self.items[eventId]
        return Operation(operation)

    def insert(self, *, calendarId, body, sendUpdates):
        def operation():
            self.insert_count += 1
            self.last_payload = body
            if self.fail_insert:
                raise HTTPStatus(503)
            if body["id"] in self.items:
                raise HTTPStatus(409)
            self.items[body["id"]] = dict(body, status="confirmed")
            return self.items[body["id"]]
        return Operation(operation)

    def freebusy(self):
        return self

    def query(self, *, body):
        return Operation(lambda: {
            "calendars": {body["items"][0]["id"]: {
                "busy": [{"start": "x", "end": "y"}] if self.busy else []
            }}
        })


class GoogleConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.google = FakeCalendar()
        future = datetime.now(ZoneInfo("Europe/Berlin")).date() + timedelta(days=10)
        start = datetime.combine(future, datetime.min.time(), ZoneInfo("Europe/Berlin")).replace(hour=10)
        reserve(self.db, booking_id="book-1", contact_id="crm-contact-1",
                kind="bv_training_intro", start_iso=start.isoformat(),
                calendar_is_free=lambda a, b: True)
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def confirm(self, **overrides):
        args = {
            "booking_id": "book-1",
            "service": self.google,
            "calendar_id": "primary",
            "owner_approved": True,
            "live_enabled": True,
            "learning_interest_verified": True,
        }
        args.update(overrides)
        return confirm_google_booking(self.db, **args)

    def test_rejects_automatic_write_by_default(self):
        with self.assertRaisesRegex(BookingError, "not_authorized"):
            confirm_google_booking(self.db, booking_id="book-1",
                                    service=self.google, calendar_id="primary")
        self.assertEqual(self.google.insert_count, 0)

    def test_writes_one_private_event_and_confirms_crm(self):
        result = self.confirm()
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(self.google.insert_count, 1)
        self.assertEqual(self.google.last_payload["visibility"], "private")
        self.assertNotIn("attendees", self.google.last_payload)
        self.assertNotIn("crm-contact-1", str(self.google.last_payload))
        row = self.db.execute(
            "SELECT status,google_event_id FROM crm_consultation_bookings WHERE booking_id='book-1'"
        ).fetchone()
        self.assertEqual(row, ("confirmed", result["google_event_id"]))

    def test_confirm_idempotent(self):
        self.confirm()
        result = self.confirm()
        self.assertTrue(result["duplicate"])
        self.assertEqual(self.google.insert_count, 1)

    def test_reconcile_remote_success_after_local_failure(self):
        self.confirm()
        self.db.execute("""
            UPDATE crm_consultation_bookings SET status='pending',google_event_id=NULL
            WHERE booking_id='book-1'
        """)
        self.db.commit()
        result = self.confirm()
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(self.google.insert_count, 1)

    def test_calendar_busy_blocks_creation(self):
        self.google.busy = True
        with self.assertRaisesRegex(BookingError, "calendar_busy"):
            self.confirm()
        self.assertEqual(self.google.insert_count, 0)

    def test_google_insert_error_stays_pending(self):
        self.google.fail_insert = True
        with self.assertRaisesRegex(BookingError, "insert_uncertain"):
            self.confirm()
        self.assertEqual(self.db.execute(
            "SELECT status FROM crm_consultation_bookings WHERE booking_id='book-1'"
        ).fetchone()[0], "pending")

    def test_google_lookup_error_stays_pending(self):
        self.google.fail_lookup = True
        with self.assertRaisesRegex(BookingError, "lookup_failed"):
            self.confirm()
        self.assertEqual(self.google.insert_count, 0)

    def test_requires_verified_learning_interest(self):
        with self.assertRaisesRegex(BookingError, "learning_interest_not_verified"):
            self.confirm(learning_interest_verified=False)
        self.assertEqual(self.google.insert_count, 0)

    def test_mismatched_google_event_is_rejected(self):
        event_id = event_id_for_booking("book-1")
        self.google.items[event_id] = {
            "id": event_id, "status": "confirmed",
            "extendedProperties": {"private": {"regresolog_booking_hash": "wrong"}},
            "start": {"dateTime": "2030-01-01T10:00:00+00:00"},
            "end": {"dateTime": "2030-01-01T10:20:00+00:00"},
        }
        with self.assertRaisesRegex(BookingError, "identity_mismatch"):
            self.confirm()
        self.assertEqual(self.google.insert_count, 0)

    def test_cancelled_booking_cannot_be_confirmed(self):
        cancel(self.db, "book-1")
        self.db.commit()
        with self.assertRaisesRegex(BookingError, "booking_cancelled"):
            self.confirm()

    def test_requires_committed_reservation(self):
        self.db.execute("SELECT 1")
        self.db.execute("UPDATE crm_consultation_bookings SET contact_id=contact_id")
        with self.assertRaisesRegex(BookingError, "commit_pending_reservation_first"):
            self.confirm()
        self.db.rollback()


if __name__ == "__main__":
    unittest.main()
