"""Explicitly authorized Google Calendar confirmation for pending CRM bookings.

This module performs no network calls on import. Never wire it to an
unauthenticated route, an automated sales agent, or the Telegram scheduler.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone

from crm_consultation_booking_v1 import ALLOWED_KINDS, BookingError, _utc, google_freebusy_adapter, normalize_slot


def event_id_for_booking(booking_id: str) -> str:
    # Google Calendar accepts lowercase base32hex IDs (digits 0-9, letters a-v).
    # Hexadecimal digest is a subset; deterministic across retries.
    return "r" + hashlib.sha256(booking_id.encode("utf-8")).hexdigest()[:48]


def _http_status(exc) -> int | None:
    status = getattr(getattr(exc, "resp", None), "status", None)
    try:
        return int(status)
    except (ValueError, TypeError):
        return None


def _lookup_event(service, calendar_id: str, event_id: str):
    try:
        return service.events().get(calendarId=calendar_id, eventId=event_id).execute()
    except Exception as exc:
        if _http_status(exc) == 404:
            return None
        raise BookingError("calendar_event_lookup_failed") from exc


def _validate_event(event: dict, *, event_id: str, booking_id: str, start: datetime, end: datetime):
    if not isinstance(event, dict) or event.get("id") != event_id or event.get("status") == "cancelled":
        raise BookingError("google_event_identity_mismatch")
    private = (event.get("extendedProperties") or {}).get("private") or {}
    expected_hash = hashlib.sha256(booking_id.encode("utf-8")).hexdigest()
    if private.get("regresolog_booking_hash") != expected_hash:
        raise BookingError("google_event_identity_mismatch")
    try:
        actual_start = datetime.fromisoformat(event["start"]["dateTime"].replace("Z", "+00:00"))
        actual_end = datetime.fromisoformat(event["end"]["dateTime"].replace("Z", "+00:00"))
    except (KeyError, ValueError, TypeError) as exc:
        raise BookingError("google_event_time_unverified") from exc
    if actual_start.tzinfo is None or actual_end.tzinfo is None:
        raise BookingError("google_event_time_unverified")
    if _utc(actual_start) != _utc(start) or _utc(actual_end) != _utc(end):
        raise BookingError("google_event_time_mismatch")



def _notify_confirmed(connection, booking_id, contact_id, kind, start_utc, end_utc, notification_context=None):
    """Best-effort admin notification; never undo a confirmed booking."""
    import os
    import logging
    from zoneinfo import ZoneInfo
    try:
        import requests
        chat = os.getenv("CRM_OUTBOX_ADMIN_CHAT_ID", "").strip()
        token = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN") or os.getenv("TG_BOT_TOKEN") or "").strip()
        if not chat or not token or not os.getenv("CRM_OUTBOX_ADMIN_USER_IDS"):
            return {"notification_status": "not_configured"}
        connection.execute("CREATE TABLE IF NOT EXISTS crm_booking_admin_notifications_v1 (booking_id TEXT PRIMARY KEY, sent_at TEXT NOT NULL)")
        connection.commit()
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT 1 FROM crm_booking_admin_notifications_v1 WHERE booking_id=?", (booking_id,)).fetchone():
            connection.commit()
            return {"notification_status": "already_sent"}
        start = datetime.fromisoformat(start_utc.replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
        test = booking_id.startswith("sandbox-") and contact_id == "sandbox"
        end = datetime.fromisoformat(end_utc.replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
        details = notification_context or {}
        name = ""
        if not test:
            # Discover only known contact-name columns; never guess identity.
            for table in ("crm_v2_contacts", "crm_contacts"):
                cols = {row[1] for row in connection.execute("PRAGMA table_info(" + table + ")")}
                key = next((c for c in ("contact_id", "id") if c in cols), None)
                field = next((c for c in ("display_name", "full_name", "name", "username") if c in cols), None)
                if key and field:
                    row = connection.execute("SELECT " + field + " FROM " + table + " WHERE " + key + "=?", (contact_id,)).fetchone()
                    if row and row[0]:
                        name = str(row[0])[:200]
                        break
        message = ("📅 Нова консультація" + (" [TEST]" if test else "") +
                   "\nКлієнт: " + ("AI Sandbox" if test else (name or str(contact_id))) +
                   "\nТип: " + ("БВ — 20 хв" if kind == "bv_training_intro" else ("Консультація — " + str(ALLOWED_KINDS[kind]) + " хв")) +
                   "\nДата і час: " + start.strftime("%d.%m.%Y о %H:%M") +
                   " (Німеччина)\n✅ Google Calendar підтверджено")
        message += "\nЗакінчення: " + end.strftime("%H:%M") + "\nID бронювання: " + str(booking_id)
        if not test and name:
            message += "\nCRM ID: " + str(contact_id)
        for key, label, limit in (("product", "Продукт", 200), ("channel", "Канал", 80), ("telegram_username", "Telegram клієнта", 80), ("summary", "Підсумок діалогу (AI)", 1000)):
            value = str(details.get(key) or "").strip()
            if value:
                message += "\n" + label + ": " + value[:limit]
        response = requests.post("https://api.telegram.org/bot" + token + "/sendMessage",
                                 json={"chat_id": chat, "text": message}, timeout=10)
        if not response.ok or not response.json().get("ok"):
            raise RuntimeError("telegram_send_failed")
        connection.execute("INSERT INTO crm_booking_admin_notifications_v1 VALUES (?, ?)",
                           (booking_id, datetime.now(timezone.utc).isoformat()))
        connection.commit()
        return {"notification_status": "sent"}
    except Exception:
        connection.rollback()
        logging.getLogger(__name__).warning("Booking admin notification failed")
        return {"notification_status": "failed"}


def confirm_google_booking(
    connection: sqlite3.Connection,
    *,
    booking_id: str,
    service,
    calendar_id: str,
    owner_approved: bool = False,
    live_enabled: bool = False,
    learning_interest_verified: bool = False,
    notification_context: dict | None = None,
):
    """Owner-only, opt-in write. Caller must commit the pending reservation first.

    Uses BEGIN IMMEDIATE to serialize confirmations in this SQLite database.
    A deterministic Google event ID and event.get() reconcile a prior remote
    success if the local database commit failed. Google Free/Busy is rechecked
    immediately before insert, but Google does not offer atomic slot locking:
    an independent calendar writer may still race this operation.
    """
    if owner_approved is not True or live_enabled is not True:
        raise BookingError("live_calendar_write_not_authorized")
    if not calendar_id or not isinstance(calendar_id, str):
        raise BookingError("calendar_id_required")
    if not booking_id or not isinstance(booking_id, str):
        raise BookingError("booking_id_required")
    if connection.in_transaction:
        raise BookingError("commit_pending_reservation_first")

    event_id = event_id_for_booking(booking_id)
    connection.execute("BEGIN IMMEDIATE")
    try:
        row = connection.execute("""
            SELECT contact_id, kind, start_utc, end_utc, status, google_event_id
            FROM crm_consultation_bookings WHERE booking_id=?
        """, (booking_id,)).fetchone()
        if row is None:
            raise BookingError("booking_not_found")
        contact_id, kind, start_utc, end_utc, status, recorded_id = row
        if status == "cancelled":
            raise BookingError("booking_cancelled")
        if recorded_id and recorded_id != event_id:
            raise BookingError("google_event_identity_mismatch")
        if status == "confirmed":
            if recorded_id != event_id:
                raise BookingError("confirmed_without_matching_event")
            connection.commit()
            return {"booking_id": booking_id, "status": "confirmed", "google_event_id": event_id, "duplicate": True, **_notify_confirmed(connection, booking_id, contact_id, kind, start_utc, end_utc, notification_context)}
        if status != "pending":
            raise BookingError("unexpected_booking_status")
        if kind == "bv_training_intro" and learning_interest_verified is not True:
            raise BookingError("learning_interest_not_verified")

        start, end = normalize_slot(start_utc, kind)
        if _utc(start) != start_utc or _utc(end) != end_utc:
            raise BookingError("booking_time_integrity_failed")

        event = _lookup_event(service, calendar_id, event_id)
        if event is None:
            try:
                available = google_freebusy_adapter(service, calendar_id)(start, end)
            except Exception as exc:
                raise BookingError("calendar_unavailable") from exc
            if available is not True:
                raise BookingError("calendar_busy_or_unverified")

            title = ("Консультація БВ — 20 хв" if kind == "bv_training_intro"
                     else ("Консультація — " + str(ALLOWED_KINDS[kind]) + " хв"))
            if booking_id.startswith("sandbox-") and contact_id == "sandbox":
                title = "[TEST] " + title
            details = notification_context or {}
            platform = str(details.get("channel") or "")
            if platform in ("Telegram", "Zoom"):
                title += " — " + platform
            payload = {
                "id": event_id,
                "summary": title,
                "visibility": "private",
                "description": "\n".join(str(details.get(k) or "")[:1000] for k in ("product", "channel", "telegram_username", "summary")),
                "start": {"dateTime": start.isoformat(), "timeZone": "Europe/Berlin"},
                "end": {"dateTime": end.isoformat(), "timeZone": "Europe/Berlin"},
                "extendedProperties": {"private": {
                    "regresolog_booking_hash": hashlib.sha256(booking_id.encode("utf-8")).hexdigest()
                }},
            }
            try:
                event = service.events().insert(
                    calendarId=calendar_id, body=payload, sendUpdates="none"
                ).execute()
            except Exception as exc:
                if _http_status(exc) != 409:
                    raise BookingError("calendar_event_insert_uncertain") from exc
                event = _lookup_event(service, calendar_id, event_id)
                if event is None:
                    raise BookingError("calendar_event_conflict_unverified")

        _validate_event(event, event_id=event_id, booking_id=booking_id, start=start, end=end)
        connection.execute("""
            UPDATE crm_consultation_bookings
            SET status='confirmed', google_event_id=?
            WHERE booking_id=? AND status='pending'
        """, (event_id, booking_id))
        connection.commit()
        return {"booking_id": booking_id, "status": "confirmed", "google_event_id": event_id, "duplicate": False, **_notify_confirmed(connection, booking_id, contact_id, kind, start_utc, end_utc, notification_context)}
    except Exception:
        connection.rollback()
        raise
