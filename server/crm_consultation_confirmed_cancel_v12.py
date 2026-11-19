"""Explicitly approved owner-only Google-confirmed cancellation; no work on import."""
from __future__ import annotations
import os
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from crm_consultation_booking_v1 import BookingError, init_bookings
from crm_google_calendar_confirmation_v1 import event_id_for_booking, _lookup_event, _validate_event
from datetime import datetime, timezone

class ConfirmedCancelRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    owner_approved: bool = False

def create_confirmed_cancel_router(*, admin_auth, db_connect, google_service_factory, prefix=''):
    router = APIRouter(prefix=prefix, tags=['crm'])
    @router.post('/consultations/{booking_id}/cancel-confirmed')
    def cancel_confirmed(booking_id: str, payload: ConfirmedCancelRequest, _: object = Depends(admin_auth)):
        if os.getenv('CRM_GOOGLE_CALENDAR_LIVE_ENABLED') != '1':
            raise HTTPException(403, 'calendar_live_disabled')
        if payload.owner_approved is not True:
            raise HTTPException(403, 'owner_approval_required')
        calendar_id = os.getenv('CRM_GOOGLE_CALENDAR_ID', '').strip()
        if not calendar_id:
            raise HTTPException(503, 'calendar_id_not_configured')
        if not booking_id or len(booking_id) > 128:
            raise HTTPException(422, 'invalid_booking_id')
        db = db_connect()
        try:
            db.commit()
            db.execute('BEGIN IMMEDIATE')
            init_bookings(db)
            row = db.execute('''SELECT start_utc,end_utc,status,google_event_id
                FROM crm_consultation_bookings WHERE booking_id=?''', (booking_id,)).fetchone()
            if row is None:
                raise BookingError('booking_not_found')
            start_utc, end_utc, status, event_id = row
            expected = event_id_for_booking(booking_id)
            if status == 'cancelled' and event_id == expected:
                db.commit()
                return {'booking_id':booking_id,'status':'cancelled','duplicate':True}
            if status != 'confirmed' or event_id != expected:
                raise BookingError('confirmed_google_booking_required')
            service = google_service_factory()
            event = _lookup_event(service, calendar_id, expected)
            if event is None:
                raise BookingError('google_event_missing_manual_reconciliation_required')
            start = datetime.fromisoformat(start_utc.replace('Z','+00:00'))
            end = datetime.fromisoformat(end_utc.replace('Z','+00:00'))
            _validate_event(event, event_id=expected, booking_id=booking_id, start=start, end=end)
            try:
                service.events().delete(calendarId=calendar_id,eventId=expected,sendUpdates='none').execute()
            except Exception as exc:
                raise BookingError('google_delete_uncertain_manual_reconciliation_required') from exc
            # Google delete succeeded; DB failure must be reconciled manually before retry.
            changed = db.execute('''UPDATE crm_consultation_bookings SET status='cancelled'
                WHERE booking_id=? AND status='confirmed' AND google_event_id=?''',
                (booking_id, expected)).rowcount
            if changed != 1:
                raise BookingError('local_state_changed_manual_reconciliation_required')
            db.commit()
            return {'booking_id':booking_id,'status':'cancelled','duplicate':False}
        except BookingError as exc:
            db.rollback()
            raise HTTPException(409,str(exc)) from exc
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    return router
