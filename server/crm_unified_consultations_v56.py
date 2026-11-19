"""Read-only consultation overview; no Google API access or writes."""
from fastapi import APIRouter, Depends, HTTPException
from crm_consultation_booking_v1 import BERLIN
from datetime import datetime, timezone

def overview(connection, *, limit=50, contact_id=None):
    if not isinstance(limit,int) or isinstance(limit,bool) or not 1 <= limit <= 200:
        raise ValueError("invalid_limit")
    if contact_id is not None and (not isinstance(contact_id,str) or not 1 <= len(contact_id) <= 128):
        raise ValueError("invalid_contact_id")
    exists = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='crm_consultation_bookings'").fetchone()
    if not exists:
        return {"items":[],"count":0,"table_initialized":False,"read_only":True}
    query = """SELECT booking_id,contact_id,kind,start_utc,end_utc,status,google_event_id
        FROM crm_consultation_bookings"""
    args=[]
    if contact_id:
        query+=" WHERE contact_id=?"
        args.append(contact_id)
    query+=" ORDER BY start_utc DESC, booking_id DESC LIMIT ?"
    args.append(limit)
    rows=connection.execute(query,args).fetchall()
    keys=["booking_id","contact_id","kind","start_utc","end_utc","status","google_event_id"]
    items=[]
    for row in rows:
        item=dict(zip(keys,row))
        item["calendar_event_linked"]=bool(item.pop("google_event_id"))
        item["start_berlin"]=datetime.fromisoformat(item["start_utc"].replace("Z","+00:00")).astimezone(BERLIN).isoformat()
        item["end_berlin"]=datetime.fromisoformat(item["end_utc"].replace("Z","+00:00")).astimezone(BERLIN).isoformat()
        items.append(item)
    return {"items":items,"count":len(items),"table_initialized":True,"read_only":True}

def make_router(admin_auth, db_connect):
    router=APIRouter(tags=["crm"])
    @router.get("/consultations/overview")
    def consultation_overview(limit:int=50,contact_id:str|None=None,_:object=Depends(admin_auth)):
        db=db_connect()
        try:
            try:
                return overview(db,limit=limit,contact_id=contact_id)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
        finally:
            db.close()
    return router
