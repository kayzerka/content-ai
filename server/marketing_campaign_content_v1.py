"""Editorial content library. No delivery or publication side effects."""
import json
from uuid import uuid4
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from marketing_campaign_core_v1 import read, now
from marketing_campaign_planner_v1 import planner_schema, Revision, generate
import stories_sales_method_v1 as stories

class ContentEdit(BaseModel):
    revision: int = Field(ge=1)
    text: str = Field(min_length=1,max_length=20000)

def schema(db):
    planner_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_content_v1 (
      id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, plan_revision INTEGER NOT NULL,
      item_index INTEGER NOT NULL, brief_json TEXT NOT NULL, revision INTEGER NOT NULL,
      status TEXT NOT NULL, UNIQUE(campaign_id,plan_revision,item_index))""")
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_content_version_v1 (
      content_id TEXT NOT NULL, revision INTEGER NOT NULL, text TEXT NOT NULL,
      created_at TEXT NOT NULL, PRIMARY KEY(content_id,revision))""")

def get(db,cid,tid):
    row=db.execute("SELECT * FROM marketing_content_v1 WHERE campaign_id=? AND id=?",(cid,tid)).fetchone()
    if not row: raise HTTPException(404,"content_not_found")
    result=dict(row)
    result["brief"]=json.loads(result.pop("brief_json"))
    version=db.execute("SELECT text FROM marketing_content_version_v1 WHERE content_id=? AND revision=?",(tid,result["revision"])).fetchone()
    result["text"]=version[0] if version else None
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='marketing_imported_story_v1'").fetchone():
        imported=db.execute("""SELECT i.publication_id,i.media_id,i.account_id,i.provenance,p.scheduled_utc AS published_at
            FROM marketing_imported_story_v1 i JOIN marketing_publication_v1 p ON p.id=i.publication_id
            WHERE i.content_id=?""",(tid,)).fetchone()
        if imported:
            result["existing_story"]=dict(imported)
            frames=db.execute("""SELECT i.content_id,i.media_id,p.scheduled_utc
                FROM marketing_imported_story_v1 i
                JOIN marketing_publication_v1 p ON p.id=i.publication_id
                JOIN marketing_content_v1 c ON c.id=i.content_id
                WHERE p.campaign_id=? AND json_extract(c.brief_json,'$.date')=?
                AND p.status='PUBLISHED'
                ORDER BY p.scheduled_utc,i.media_id""",(cid,result["brief"].get("date"))).fetchall()
            result["existing_story"]["storytelling_index"]=next((n for n,frame in enumerate(frames,1) if frame["content_id"]==tid),None)
            result["existing_story"]["storytelling_count"]=len(frames)
    result["publication_locked"]=stories.task_locked(db,tid)
    return result

def register(router,auth,connect):
    @router.post("/marketing/v1/campaigns/{cid}/content",dependencies=[Depends(auth)])
    def materialize(cid:str,body:Revision):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                if c["revision"]!=body.revision or c["status"]!="PLAN_READY" or c["product_stale"]:
                    raise HTTPException(409,"revision_state_or_product_conflict")
                row=db.execute("SELECT revision,payload_json FROM marketing_campaign_artifact_v1 WHERE campaign_id=? AND kind='plan' ORDER BY revision DESC LIMIT 1",(cid,)).fetchone()
                if not row: raise HTTPException(409,"plan_missing")
                for i,brief in enumerate(json.loads(row[1])):
                    db.execute("INSERT OR IGNORE INTO marketing_content_v1 VALUES(?,?,?,?,?,?,?)",
                        (uuid4().hex,cid,row[0],i,json.dumps(brief,ensure_ascii=False),0,"DRAFT"))
                return [get(db,cid,r[0]) for r in db.execute("SELECT id FROM marketing_content_v1 WHERE campaign_id=? ORDER BY item_index",(cid,))]
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/content",dependencies=[Depends(auth)])
    def listing(cid:str):
        db=connect()
        try:
            schema(db)
            read(db,cid)
            return [get(db,cid,r[0]) for r in db.execute("SELECT id FROM marketing_content_v1 WHERE campaign_id=? ORDER BY item_index",(cid,))]
        finally: db.close()

    @router.put("/marketing/v1/campaigns/{cid}/content/{tid}",dependencies=[Depends(auth)])
    def edit(cid:str,tid:str,body:ContentEdit):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                t=get(db,cid,tid)
                if t.get("existing_story") or (stories.rolling(c) and stories.task_locked(db,tid)):
                    raise HTTPException(409,"Stories вже опублікована або запланована; редагування заблоковано.")
                if c["product_stale"] or (c["status"] not in ("PLAN_READY","REVIEW_REQUIRED") and not stories.rolling(c)) or body.revision!=t["revision"]+1:
                    raise HTTPException(409,"revision_state_or_product_conflict")
                if t["revision"]==0 and body.revision==1:
                    from marketing_studio_draft_v1 import carry_first_studio_revision
                    carry_first_studio_revision(db,cid,tid)
                db.execute("INSERT INTO marketing_content_version_v1 VALUES(?,?,?,?)",(tid,body.revision,body.text,now()))
                db.execute("UPDATE marketing_content_v1 SET revision=?,status='REVIEW_REQUIRED' WHERE id=?",(body.revision,tid))
                db.execute("UPDATE marketing_campaign_v1 SET status=?,revision=revision+1,updated_at=? WHERE id=?",(c["status"] if stories.rolling(c) else "REVIEW_REQUIRED",now(),cid))
                return get(db,cid,tid)
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/approve",dependencies=[Depends(auth)])
    def approve(cid:str,tid:str,body:Revision):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                t=get(db,cid,tid)
                if c["product_stale"] or (c["status"]!="REVIEW_REQUIRED" and not stories.rolling(c)) or (stories.rolling(c) and stories.task_locked(db,tid)) or t["status"]!="REVIEW_REQUIRED" or t["revision"]!=body.revision:
                    raise HTTPException(409,"revision_state_or_product_conflict")
                db.execute("UPDATE marketing_content_v1 SET status='APPROVED' WHERE id=?",(tid,))
                remaining=db.execute("SELECT COUNT(*) FROM marketing_content_v1 WHERE campaign_id=? AND status!='APPROVED'",(cid,)).fetchone()[0]
                if stories.rolling(c):
                    db.execute("UPDATE marketing_campaign_v1 SET revision=revision+1,updated_at=? WHERE id=?",(now(),cid))
                elif not remaining:
                    db.execute("UPDATE marketing_campaign_v1 SET status='READY',revision=revision+1,updated_at=? WHERE id=?",(now(),cid))
                return get(db,cid,tid)
        finally: db.close()
