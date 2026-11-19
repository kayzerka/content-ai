"""Admin-only pending consultation management. No Google event writes."""
from __future__ import annotations

import os
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from crm_consultation_booking_v1 import (BookingError, _utc, cancel, google_freebusy_adapter,
                                         init_bookings, normalize_slot)


class RescheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_iso: str


def create_management_router(*, admin_auth, db_connect, google_service_factory, prefix=""):
    router = APIRouter(prefix=prefix, tags=["crm"])

    @router.post("/consultations/{booking_id}/cancel")
    def cancel_pending(booking_id: str, _: object = Depends(admin_auth)):
        if not booking_id or len(booking_id) > 128:
            raise HTTPException(422, "invalid_booking_id")
        db = db_connect()
        try:
            db.commit()
            db.execute("BEGIN IMMEDIATE")
            init_bookings(db)
            row = db.execute("SELECT status,google_event_id FROM crm_consultation_bookings WHERE booking_id=?", (booking_id,)).fetchone()
            if row is None:
                raise BookingError("booking_not_found")
            if row[0] == "cancelled" and not row[1]:
                db.commit()
                return {"booking_id": booking_id, "status": "cancelled", "duplicate": True}
            if row[0] != "pending" or row[1]:
                raise BookingError("confirmed_booking_requires_google_reconciliation")
            cancel(db, booking_id)
            db.commit()
            return {"booking_id": booking_id, "status": "cancelled", "duplicate": False}
        except BookingError as exc:
            db.rollback()
            raise HTTPException(409, str(exc)) from exc
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @router.post("/consultations/{booking_id}/reschedule")
    def reschedule_pending(booking_id: str, payload: RescheduleRequest, _: object = Depends(admin_auth)):
        if os.getenv("CRM_GOOGLE_CALENDAR_RESERVATION_ENABLED") != "1":
            raise HTTPException(403, "calendar_reservation_disabled")
        calendar_id = os.getenv("CRM_GOOGLE_CALENDAR_ID", "").strip()
        if not calendar_id:
            raise HTTPException(503, "calendar_id_not_configured")
        if not booking_id or len(booking_id) > 128:
            raise HTTPException(422, "invalid_booking_id")
        db = db_connect()
        try:
            db.commit()
            db.execute("BEGIN IMMEDIATE")
            init_bookings(db)
            row = db.execute("SELECT kind,start_utc,status,google_event_id FROM crm_consultation_bookings WHERE booking_id=?", (booking_id,)).fetchone()
            if row is None:
                raise BookingError("booking_not_found")
            kind, old_start, status, event_id = row
            if status != "pending" or event_id:
                raise BookingError("only_unconfirmed_booking_can_reschedule")
            start, end = normalize_slot(payload.start_iso, kind)
            if old_start == _utc(start):
                db.commit()
                return {"booking_id": booking_id, "status": "pending", "duplicate": True}
            conflict = db.execute("""SELECT 1 FROM crm_consultation_bookings
                WHERE booking_id != ? AND status IN ('pending','confirmed')
                  AND start_utc < ? AND end_utc > ? LIMIT 1""",
                (booking_id, _utc(end), _utc(start))).fetchone()
            if conflict:
                raise BookingError("crm_slot_conflict")
            try:
                free = google_freebusy_adapter(google_service_factory(), calendar_id)(start, end)
            except Exception as exc:
                raise BookingError("calendar_unavailable") from exc
            if free is not True:
                raise BookingError("calendar_busy_or_unverified")
            db.execute("""UPDATE crm_consultation_bookings SET start_utc=?, end_utc=?
                WHERE booking_id=? AND status='pending' AND google_event_id IS NULL""",
                (_utc(start), _utc(end), booking_id))
            db.commit()
            return {"booking_id": booking_id, "status": "pending", "duplicate": False}
        except BookingError as exc:
            db.rollback()
            raise HTTPException(409, str(exc)) from exc
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    return router
