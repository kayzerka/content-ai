
"""Admin-only consultation reservation API. No live calendar writes."""

import os
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from crm_consultation_booking_v1 import (
    BookingError,
    init_bookings,
    reserve,
    google_freebusy_adapter,
)


class ReservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_id: str = Field(min_length=1, max_length=128)
    contact_id: str = Field(min_length=1, max_length=128)
    kind: str
    start_iso: str


def create_reservation_router(
    *, admin_auth, db_connect, google_service_factory,
    prefix=""
):
    router = APIRouter(prefix=prefix, tags=["crm"])

    @router.post("/consultations/reserve")
    def reserve_consultation(
        payload: ReservationRequest,
        _: object = Depends(admin_auth),
    ):
        if os.getenv("CRM_GOOGLE_CALENDAR_RESERVATION_ENABLED") != "1":
            raise HTTPException(403, "calendar_reservation_disabled")

        calendar_id = os.getenv("CRM_GOOGLE_CALENDAR_ID", "").strip()
        if not calendar_id:
            raise HTTPException(503, "calendar_id_not_configured")

        db = db_connect()
        try:
            # Existing CRM schema initialization may open a transaction.
            db.commit()

            # Serialize overlapping reservation attempts.
            db.execute("BEGIN IMMEDIATE")

            init_bookings(db)

            service = google_service_factory()
            freebusy = google_freebusy_adapter(service, calendar_id)

            result = reserve(
                db,
                booking_id=payload.booking_id,
                contact_id=payload.contact_id,
                kind=payload.kind,
                start_iso=payload.start_iso,
                calendar_is_free=freebusy,
            )

            db.commit()
            return result

        except BookingError as exc:
            db.rollback()
            raise HTTPException(409, str(exc)) from exc
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    return router
