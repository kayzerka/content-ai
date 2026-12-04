"""Media references for editorial review, not proof of asset existence or delivery."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from marketing_campaign_content_v1 import schema as content_schema, get
from marketing_campaign_core_v1 import read, now
from stories_sales_method_v1 import rolling, task_locked

class MediaReference(BaseModel):
    revision:int=Field(ge=1)
    studio_job_id:str=Field(min_length=1,max_length=200)
    asset_id:str=Field(min_length=1,max_length=200)
    kind:Literal["image","video"]

def schema(db):
    content_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_media_reference_v1 (
      content_id TEXT NOT NULL, revision INTEGER NOT NULL, studio_job_id TEXT NOT NULL,
      asset_id TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY(content_id,revision,asset_id))""")

def register(router,auth,connect):
    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/media-references",dependencies=[Depends(auth)])
    def attach(cid:str,tid:str,body:MediaReference):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                t=get(db,cid,tid)
                if c["product_stale"] or (c["status"]!="REVIEW_REQUIRED" and not rolling(c)) or (rolling(c) and task_locked(db,tid)) or t.get("existing_story") or t["status"]!="REVIEW_REQUIRED" or t["revision"]!=body.revision:
                    raise HTTPException(409,"media_revision_or_state_conflict")
                old=db.execute("SELECT studio_job_id,kind FROM marketing_media_reference_v1 WHERE content_id=? AND revision=? AND asset_id=?",(tid,body.revision,body.asset_id)).fetchone()
                if old and tuple(old)!=(body.studio_job_id,body.kind):
                    raise HTTPException(409,"media_reference_conflict")
                db.execute("INSERT OR IGNORE INTO marketing_media_reference_v1 VALUES(?,?,?,?,?,?)",(tid,body.revision,body.studio_job_id,body.asset_id,body.kind,now()))
                return {"status":"UNVERIFIED_REFERENCE","outbound":False}
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/content/{tid}/media-references",dependencies=[Depends(auth)])
    def listing(cid:str,tid:str):
        db=connect()
        try:
            schema(db)
            t=get(db,cid,tid)
            return [dict(r, current=r["revision"]==t["revision"],status="UNVERIFIED_REFERENCE") for r in db.execute("SELECT * FROM marketing_media_reference_v1 WHERE content_id=? ORDER BY revision,created_at",(tid,))]
        finally: db.close()
