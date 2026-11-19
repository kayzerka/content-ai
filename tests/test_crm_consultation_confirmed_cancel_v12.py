import os, sys, sqlite3, tempfile
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from crm_consultation_booking_v1 import init_bookings, _utc
from crm_google_calendar_confirmation_v1 import event_id_for_booking
from crm_consultation_confirmed_cancel_v12 import create_confirmed_cancel_router
import hashlib

class Request:
    def __init__(self, result): self.result=result
    def execute(self): return self.result
class Events:
    def __init__(self,event): self.event=event; self.deleted=0
    def get(self,**kwargs): return Request(self.event)
    def delete(self,**kwargs): self.deleted+=1; return Request({})
class Service:
    def __init__(self,event): self.ev=Events(event)
    def events(self): return self.ev

def setup():
    tmp=tempfile.TemporaryDirectory(); path=Path(tmp.name)/'db.sqlite'
    def db(): return sqlite3.connect(path)
    booking_id='v12-example'; event_id=event_id_for_booking(booking_id)
    start=datetime(2030,1,10,10,tzinfo=timezone.utc); end=start+timedelta(hours=1)
    conn=db(); init_bookings(conn)
    conn.execute('''INSERT INTO crm_consultation_bookings VALUES (?,?,?,?,?,?,?,?)''',
        (booking_id,'contact','general',_utc(start),_utc(end),'confirmed',event_id,_utc(datetime.now(timezone.utc))))
    conn.commit(); conn.close()
    event={'id':event_id,'status':'confirmed','start':{'dateTime':start.isoformat()},'end':{'dateTime':end.isoformat()},
      'extendedProperties':{'private':{'regresolog_booking_hash':hashlib.sha256(booking_id.encode()).hexdigest()}}}
    service=Service(event)
    def auth(): return True
    app=FastAPI(); app.include_router(create_confirmed_cancel_router(admin_auth=auth,db_connect=db,google_service_factory=lambda:service,prefix='/api/crm'))
    return tmp,db,service,TestClient(app)

def test_disabled_and_owner_approval():
    tmp,db,service,client=setup()
    try:
        url='/api/crm/consultations/v12-example/cancel-confirmed'
        with patch.dict(os.environ,{'CRM_GOOGLE_CALENDAR_LIVE_ENABLED':'0','CRM_GOOGLE_CALENDAR_ID':'test'}):
            assert client.post(url,json={'owner_approved':True}).status_code==403
        with patch.dict(os.environ,{'CRM_GOOGLE_CALENDAR_LIVE_ENABLED':'1','CRM_GOOGLE_CALENDAR_ID':'test'}):
            assert client.post(url,json={'owner_approved':False}).status_code==403
        assert service.ev.deleted==0
    finally: tmp.cleanup()

def test_cancel_confirmed_and_idempotent_retry():
    tmp,db,service,client=setup()
    try:
        url='/api/crm/consultations/v12-example/cancel-confirmed'
        with patch.dict(os.environ,{'CRM_GOOGLE_CALENDAR_LIVE_ENABLED':'1','CRM_GOOGLE_CALENDAR_ID':'test'}):
            r=client.post(url,json={'owner_approved':True}); assert r.status_code==200,r.text
            assert r.json()['status']=='cancelled'
            assert client.post(url,json={'owner_approved':True}).json()['duplicate'] is True
        assert service.ev.deleted==1
        conn=db(); assert conn.execute('SELECT status FROM crm_consultation_bookings').fetchone()[0]=='cancelled'; conn.close()
    finally: tmp.cleanup()

def test_identity_mismatch_blocks_delete():
    tmp,db,service,client=setup()
    try:
        service.ev.event['extendedProperties']['private']['regresolog_booking_hash']='wrong'
        with patch.dict(os.environ,{'CRM_GOOGLE_CALENDAR_LIVE_ENABLED':'1','CRM_GOOGLE_CALENDAR_ID':'test'}):
            r=client.post('/api/crm/consultations/v12-example/cancel-confirmed',json={'owner_approved':True})
            assert r.status_code==409
        assert service.ev.deleted==0
    finally: tmp.cleanup()
