
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from crm_consultation_booking_v1 import reserve, BookingError


def test_reservation_transaction_and_conflict():
    db = sqlite3.connect(":memory:")
    try:
        start = (
            datetime.now(ZoneInfo("Europe/Berlin"))
            + timedelta(days=7)
        ).replace(hour=10, minute=0, second=0, microsecond=0)

        db.execute("BEGIN IMMEDIATE")

        first = reserve(
            db,
            booking_id="reservation-test-1",
            contact_id="contact-test-1",
            kind="general",
            start_iso=start.isoformat(),
            calendar_is_free=lambda a, b: True,
        )
        assert first["status"] == "pending"

        try:
            reserve(
                db,
                booking_id="reservation-test-2",
                contact_id="contact-test-2",
                kind="general",
                start_iso=start.isoformat(),
                calendar_is_free=lambda a, b: True,
            )
        except BookingError as exc:
            assert str(exc) == "crm_slot_conflict"
        else:
            raise AssertionError("overlap_not_rejected")

        db.rollback()
    finally:
        db.close()
