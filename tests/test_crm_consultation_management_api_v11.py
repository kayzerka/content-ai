import os
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from crm_consultation_booking_v1 import init_bookings, reserve
from crm_consultation_management_api_v11 import create_management_router


def test_management_pending_and_fail_closed(tmp_path):
    path = tmp_path / 'crm.sqlite'
    db = sqlite3.connect(path)
    init_bookings(db)
    start = (datetime.now(ZoneInfo('Europe/Berlin')) + timedelta(days=7)).replace(hour=10,minute=0,second=0,microsecond=0)
    reserve(db, booking_id='b1',contact_id='c1',kind='general',start_iso=start.isoformat(),calendar_is_free=lambda a,b:True)
    reserve(db, booking_id='b2',contact_id='c2',kind='general',start_iso=(start+timedelta(hours=2)).isoformat(),calendar_is_free=lambda a,b:True)
    db.commit(); db.close()
    class FB:
        def query(self,body): return self
        def execute(self): return {'calendars':{'test-calendar':{'busy':[]}}}
    class Service:
        def freebusy(self): return FB()
    app = FastAPI()
    app.include_router(create_management_router(admin_auth=lambda:True,db_connect=lambda:sqlite3.connect(path),google_service_factory=Service,prefix='/api/crm'))
    c=TestClient(app)
    with patch.dict(os.environ,{'CRM_GOOGLE_CALENDAR_RESERVATION_ENABLED':'1','CRM_GOOGLE_CALENDAR_ID':'test-calendar'}):
        r=c.post('/api/crm/consultations/b1/reschedule',json={'start_iso':(start+timedelta(hours=2)).isoformat()})
        assert r.status_code==409 and r.json()['detail']=='crm_slot_conflict'
        r=c.post('/api/crm/consultations/b1/reschedule',json={'start_iso':(start+timedelta(hours=3)).isoformat()})
        assert r.status_code==200 and r.json()['status']=='pending'
        r=c.post('/api/crm/consultations/b1/reschedule',json={'start_iso':(start+timedelta(hours=3)).isoformat()})
        assert r.status_code==200 and r.json()['duplicate']
        assert c.post('/api/crm/consultations/b1/cancel').json()['status']=='cancelled'
        assert c.post('/api/crm/consultations/b1/cancel').json()['duplicate']
        assert c.post('/api/crm/consultations/b1/reschedule',json={'start_iso':start.isoformat()}).status_code==409
    db=sqlite3.connect(path)
    db.execute("UPDATE crm_consultation_bookings SET status='confirmed',google_event_id='g123' WHERE booking_id='b2'")
    db.commit();db.close()
    assert c.post('/api/crm/consultations/b2/cancel').status_code==409
    with patch.dict(os.environ,{'CRM_GOOGLE_CALENDAR_RESERVATION_ENABLED':'1','CRM_GOOGLE_CALENDAR_ID':'test-calendar'}):
        assert c.post('/api/crm/consultations/b2/reschedule',json={'start_iso':start.isoformat()}).status_code==409
