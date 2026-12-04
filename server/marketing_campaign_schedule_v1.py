"""Publication calendar; scheduling does not authorize external delivery."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from uuid import uuid4
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from marketing_campaign_core_v1 import read, now
from marketing_campaign_content_v1 import schema as content_schema, get
import stories_sales_method_v1 as stories

class Slot(BaseModel):
    content_id: str
    content_revision: int = Field(ge=1)
    local_time: datetime
    fold: int | None = Field(default=None,ge=0,le=1)

class Schedule(BaseModel):
    revision: int = Field(ge=1)
    slots: list[Slot] = Field(min_length=1,max_length=6000)

def utc_slot(value, zone, fold=None):
    if value.tzinfo is not None:
        raise HTTPException(422,"local_time_must_be_naive")
    tz=ZoneInfo(zone)
    candidates={}
    for f in (0,1):
        utc=value.replace(tzinfo=tz,fold=f).astimezone(timezone.utc)
        if utc.astimezone(tz).replace(tzinfo=None)==value:
            candidates[f]=utc
    if not candidates:
        raise HTTPException(422,"nonexistent_local_time")
    if len(set(candidates.values()))>1 and fold is None:
        raise HTTPException(422,"ambiguous_local_time_requires_fold")
    return candidates[fold if fold is not None else next(iter(candidates))]

def schema(db):
    content_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_publication_v1 (
      id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, content_id TEXT NOT NULL,
      content_revision INTEGER NOT NULL, platform TEXT NOT NULL,
      scheduled_utc TEXT NOT NULL, status TEXT NOT NULL,
      created_at TEXT NOT NULL, UNIQUE(content_id,content_revision))""")
    db.execute("CREATE INDEX IF NOT EXISTS marketing_publication_due_v1 ON marketing_publication_v1(status,scheduled_utc)")

def listing(db,cid):
    return [dict(r) for r in db.execute("SELECT * FROM marketing_publication_v1 WHERE campaign_id=? ORDER BY scheduled_utc,id",(cid,))]

def register(router,auth,connect):
    @router.get("/marketing/v1/campaigns/{cid}/schedule",dependencies=[Depends(auth)])
    def calendar(cid:str):
        db=connect()
        try:
            schema(db)
            read(db,cid)
            return listing(db,cid)
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/schedule",dependencies=[Depends(auth)])
    def schedule(cid:str,body:Schedule):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                lecture=c["draft"].get("sales_algorithm")==stories.KEY
                allowed=("READY","REVIEW_REQUIRED","SCHEDULED","ACTIVE","PAUSED") if lecture else ("READY",)
                if c["status"] not in allowed or c["revision"]!=body.revision or c["product_stale"]:
                    raise HTTPException(409,"revision_state_or_product_conflict")
                ids={r[0] for r in db.execute("""SELECT id FROM marketing_content_v1 WHERE campaign_id=? AND NOT EXISTS
                    (SELECT 1 FROM marketing_publication_v1 p WHERE p.content_id=marketing_content_v1.id )""",(cid,))}
                supplied={s.content_id for s in body.slots}
                if not supplied<=ids or len(supplied)!=len(body.slots) or (not lecture and supplied!=ids):
                    raise HTTPException(422,"schedule_requires_each_content_once")
                if lecture:
                    selected_days={get(db,cid,i)["brief"]["date"] for i in supplied}
                    expected={i for i in ids if get(db,cid,i)["brief"]["date"] in selected_days}
                    if supplied!=expected:
                        raise HTTPException(422,"Заплануйте всі матеріали вибраного дня разом.")
                for s in body.slots:
                    t=get(db,cid,s.content_id)
                    if t["status"]!="APPROVED" or t["revision"]!=s.content_revision:
                        raise HTTPException(409,"content_not_approved_or_changed")
                    if s.local_time.date().isoformat()!=t["brief"]["date"]:
                        raise HTTPException(422,"schedule_date_must_match_plan")
                    utc=utc_slot(s.local_time,c["draft"]["timezone"],s.fold)
                    if utc<=datetime.now(timezone.utc):
                        raise HTTPException(422,"schedule_in_past")
                    db.execute("INSERT INTO marketing_publication_v1 VALUES(?,?,?,?,?,?,?,?)",
                        (uuid4().hex,cid,s.content_id,s.content_revision,t["brief"]["platform"],utc.isoformat(),"SCHEDULED",now()))
                db.execute("UPDATE marketing_campaign_v1 SET status=?,revision=revision+1,updated_at=? WHERE id=?",(c["status"] if stories.rolling(c) else "SCHEDULED",now(),cid))
                return {"campaign":read(db,cid),"publications":listing(db,cid),"delivery_enabled":False}
        finally: db.close()
