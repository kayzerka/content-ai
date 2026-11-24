"""Fail-closed consultation booking core. No network or Telegram sends on import."""
from __future__ import annotations

import sqlite3
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
ALLOWED_KINDS = {"general": 60, "bv_training_intro": 20, "product_intro_short": 20, "product_intro_long": 40}

LONG_INTRO_PRODUCTS = {"regression", "bv_training", "numerology_course", "divine_flow", "mentorship"}
SHORT_INTRO_PRODUCTS = {"ethics_power", "karma_reading", "numerology_self", "horary_five", "bv_session", "bv_complex"}

def product_intro_kind(product_id):
    if product_id in LONG_INTRO_PRODUCTS:
        return "product_intro_long"
    if product_id in SHORT_INTRO_PRODUCTS:
        return "product_intro_short"
    return "general"


class BookingError(ValueError):
    pass


def normalize_slot(start_iso: str, kind: str):
    if kind not in ALLOWED_KINDS:
        raise BookingError("unknown_consultation_kind")
    try:
        start = datetime.fromisoformat(start_iso)
    except (ValueError, TypeError):
        raise BookingError("invalid_start")
    if start.tzinfo is None or start.utcoffset() is None:
        raise BookingError("timezone_required")
    start = start.astimezone(BERLIN)
    # Reject nonexistent local clock times during DST transition.
    if start.astimezone(timezone.utc).astimezone(BERLIN) != start:
        raise BookingError("nonexistent_local_time")
    end = start + timedelta(minutes=ALLOWED_KINDS[kind])
    if start.date() != end.date() or start.time() < time(9) or end.time() > time(19):
        raise BookingError("outside_working_hours")
    if start <= datetime.now(BERLIN):
        raise BookingError("start_must_be_future")
    return start, end


def init_bookings(connection: sqlite3.Connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS crm_consultation_bookings (
            booking_id TEXT PRIMARY KEY,
            contact_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            start_utc TEXT NOT NULL,
            end_utc TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','confirmed','cancelled')),
            google_event_id TEXT UNIQUE,
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_crm_consultations_time
        ON crm_consultation_bookings(start_utc,end_utc,status)
    """)


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def reserve(connection: sqlite3.Connection, *, booking_id: str, contact_id: str,
            kind: str, start_iso: str, calendar_is_free):
    """Reserve only after an external free/busy check. Caller owns transaction.

    calendar_is_free(start_aware, end_aware) must fail closed on API errors.
    No Google event is created here; status remains pending until explicit confirmation.
    """
    if not booking_id or not contact_id or len(booking_id) > 128 or len(contact_id) > 128:
        raise BookingError("invalid_identity")
    start, end = normalize_slot(start_iso, kind)
    init_bookings(connection)
    existing = connection.execute(
        "SELECT contact_id,kind,start_utc,status FROM crm_consultation_bookings WHERE booking_id=?",
        (booking_id,),
    ).fetchone()
    if existing:
        if (existing[0], existing[1], existing[2]) != (contact_id, kind, _utc(start)):
            raise BookingError("idempotency_key_conflict")
        return {"booking_id": booking_id, "status": existing[3], "duplicate": True}
    conflict = connection.execute("""
        SELECT 1 FROM crm_consultation_bookings
        WHERE status IN ('pending','confirmed') AND start_utc < ? AND end_utc > ?
        LIMIT 1
    """, (_utc(end), _utc(start))).fetchone()
    if conflict:
        raise BookingError("crm_slot_conflict")
    try:
        free = calendar_is_free(start, end)
    except Exception as exc:
        raise BookingError("calendar_unavailable") from exc
    if free is not True:
        raise BookingError("calendar_busy_or_unverified")
    connection.execute("""
        INSERT INTO crm_consultation_bookings
        (booking_id,contact_id,kind,start_utc,end_utc,status,created_at)
        VALUES (?,?,?,?,?,'pending',?)
    """, (booking_id, contact_id, kind, _utc(start), _utc(end),
          datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return {"booking_id": booking_id, "status": "pending", "duplicate": False}


def cancel(connection: sqlite3.Connection, booking_id: str):
    """Local cancellation only; caller must reconcile any Google event first."""
    row = connection.execute(
        "SELECT google_event_id FROM crm_consultation_bookings WHERE booking_id=?",
        (booking_id,),
    ).fetchone()
    if not row:
        raise BookingError("booking_not_found")
    if row[0]:
        raise BookingError("google_event_reconciliation_required")
    connection.execute(
        "UPDATE crm_consultation_bookings SET status='cancelled' WHERE booking_id=?",
        (booking_id,),
    )


def google_freebusy_adapter(service, calendar_id: str):
    """Use authenticated Google Calendar service; never treat errors as availability."""
    if not calendar_id:
        raise BookingError("calendar_id_required")

    def check(start, end):
        response = service.freebusy().query(body={
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "timeZone": "Europe/Berlin",
            "items": [{"id": calendar_id}],
        }).execute()
        calendars = response.get("calendars", {})
        entry = calendars.get(calendar_id)
        if not isinstance(entry, dict) or entry.get("errors") or "busy" not in entry:
            raise BookingError("calendar_freebusy_unverified")
        return not bool(entry["busy"])

    return check
