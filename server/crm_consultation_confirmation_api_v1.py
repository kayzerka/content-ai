"""Opt-in CRM consultation confirmation route. No Google calls on import."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from crm_consultation_booking_v1 import BookingError, init_bookings
from crm_google_calendar_confirmation_v1 import confirm_google_booking


class ConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner_approved: bool = False
    learning_interest_verified: bool = False


def create_confirmation_router(*, admin_auth, db_connect, google_service_factory, prefix="/api/crm"):
    """Explicit dependency injection: reuse existing CRM auth and DB.

    Never register this router without the existing CRM admin_auth dependency.
    The Google service factory is invoked only after auth, opt-in and approval.
    """
    router = APIRouter(prefix=prefix, tags=["crm"])

    @router.post("/consultations/{booking_id}/confirm")
    def confirm_consultation(
        booking_id: str,
        payload: ConfirmationRequest,
        _: object = Depends(admin_auth),
    ):
        if os.getenv("CRM_GOOGLE_CALENDAR_LIVE_ENABLED") != "1":
            raise HTTPException(403, "calendar_live_disabled")
        if payload.owner_approved is not True:
            raise HTTPException(403, "owner_approval_required")
        calendar_id = os.getenv("CRM_GOOGLE_CALENDAR_ID", "").strip()
        if not calendar_id:
            raise HTTPException(503, "calendar_id_not_configured")
        if not booking_id or len(booking_id) > 128:
            raise HTTPException(422, "invalid_booking_id")

        db = db_connect()
        try:
            init_bookings(db)
            db.commit()
            # Do not access Google at all when the booking is absent or ineligible.
            row = db.execute(
                "SELECT kind,status FROM crm_consultation_bookings WHERE booking_id=?",
                (booking_id,),
            ).fetchone()
            if row is None:
                raise BookingError("booking_not_found")
            if row[1] not in ("pending", "confirmed"):
                raise BookingError("booking_not_confirmable")
            if row[0] == "bv_training_intro" and payload.learning_interest_verified is not True:
                raise BookingError("learning_interest_not_verified")
            service = google_service_factory()
            return confirm_google_booking(
                db, booking_id=booking_id, service=service,
                calendar_id=calendar_id,
                owner_approved=True, live_enabled=True,
                learning_interest_verified=payload.learning_interest_verified,
            )
        except BookingError as exc:
            raise HTTPException(409, str(exc)) from exc
        finally:
            db.close()

    return router


def local_google_calendar_service():
    """Load local OAuth only when explicitly requested by an authorized route."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token = Path(__file__).resolve().parent / "data" / "google_calendar_token.json"
    if not token.is_file():
        raise RuntimeError("google_calendar_token_missing")
    scopes = [
        "https://www.googleapis.com/auth/calendar.events",
        "https://www.googleapis.com/auth/calendar.freebusy",
        "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    ]
    creds = Credentials.from_authorized_user_file(str(token), scopes=scopes)
    if not creds.valid:
        if not creds.expired or not creds.refresh_token:
            raise RuntimeError("google_calendar_credentials_invalid")
        creds.refresh(Request())
        # Do not persist refreshed credentials in this integration slice.
    return build("calendar", "v3", credentials=creds, cache_discovery=False)
