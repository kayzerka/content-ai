import sqlite3
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from crm_consultation_booking_v1 import BookingError, normalize_slot, reserve, cancel, google_freebusy_adapter

TZ = ZoneInfo("Europe/Berlin")


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        day = datetime.now(TZ).date() + timedelta(days=7)
        self.start = datetime.combine(day, datetime.min.time(), TZ).replace(hour=10).isoformat()

    def tearDown(self):
        self.db.close()

    def book(self, **kwargs):
        args = dict(booking_id="test-1", contact_id="contact-1",
                    kind="bv_training_intro", start_iso=self.start,
                    calendar_is_free=lambda a, b: True)
        args.update(kwargs)
        return reserve(self.db, **args)

    def test_pending_and_idempotent(self):
        self.assertEqual(self.book()["status"], "pending")
        self.assertTrue(self.book()["duplicate"])

    def test_conflicting_booking(self):
        self.book()
        with self.assertRaisesRegex(BookingError, "crm_slot_conflict"):
            self.book(booking_id="test-2")

    def test_idempotency_key_conflict(self):
        self.book()
        with self.assertRaisesRegex(BookingError, "idempotency_key_conflict"):
            self.book(contact_id="another")

    def test_busy_calendar(self):
        with self.assertRaisesRegex(BookingError, "calendar_busy_or_unverified"):
            self.book(calendar_is_free=lambda a, b: False)

    def test_calendar_error_fails_closed(self):
        def broken(a, b):
            raise RuntimeError("offline")
        with self.assertRaisesRegex(BookingError, "calendar_unavailable"):
            self.book(calendar_is_free=broken)

    def test_naive_time_rejected(self):
        with self.assertRaisesRegex(BookingError, "timezone_required"):
            normalize_slot("2030-12-10T10:00:00", "general")

    def test_outside_hours_rejected(self):
        with self.assertRaisesRegex(BookingError, "outside_working_hours"):
            normalize_slot(self.start.replace("T10:00:", "T18:30:"), "general")

    def test_cancel_local_pending(self):
        self.book()
        cancel(self.db, "test-1")
        self.assertEqual(self.book()["status"], "cancelled")

    def test_google_errors_fail_closed(self):
        class Service:
            def freebusy(self): return self
            def query(self, body): return self
            def execute(self): return {"calendars": {"primary": {"errors": [{"reason": "forbidden"}]}}}
        with self.assertRaisesRegex(BookingError, "calendar_unavailable"):
            self.book(calendar_is_free=google_freebusy_adapter(Service(), "primary"))


if __name__ == "__main__":
    unittest.main()
