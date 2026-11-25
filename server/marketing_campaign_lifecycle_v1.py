"""Explicit campaign lifecycle controls; no external delivery."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from marketing_campaign_core_v1 import read, now
from marketing_publication_worker_v1 import schema

class Command(BaseModel):
    revision: int = Field(ge=1)
    confirm: bool = False

TRANSITIONS = {
    "activate": ({"SCHEDULED"}, "ACTIVE"),
    "pause": ({"ACTIVE"}, "PAUSED"),
    "resume": ({"PAUSED"}, "ACTIVE"),
    "cancel": ({"DRAFT","STRATEGY_READY","PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE","PAUSED"}, "CANCELLED"),
}

def transition(db,cid,action,body):
    if action not in TRANSITIONS:
        raise HTTPException(422,"unknown_action")
    if not body.confirm:
        raise HTTPException(422,"explicit_confirmation_required")
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        allowed,target=TRANSITIONS[action]
        if c["revision"]!=body.revision or c["status"] not in allowed:
            raise HTTPException(409,"revision_or_state_conflict")
        if target=="ACTIVE":
            if c["product_stale"]:
                raise HTTPException(409,"product_stale")
            if not db.execute("SELECT 1 FROM marketing_publication_v1 WHERE campaign_id=? AND status='SCHEDULED'",(cid,)).fetchone():
                raise HTTPException(409,"no_pending_publications")
        if target=="ACTIVE":
            from marketing_campaign_preflight_v1 import inspect
            report=inspect(db,cid)
            if not report["content_ready"]:
                raise HTTPException(409,{"code":"publication_preflight_failed",
                    "blockers":report["blockers"],"scheduled_count":report["scheduled_count"]})
        if target=="CANCELLED":
            db.execute("UPDATE marketing_publication_v1 SET status='CANCELLED' WHERE campaign_id=? AND status='SCHEDULED'",(cid,))
        db.execute("UPDATE marketing_campaign_v1 SET status=?,revision=revision+1,updated_at=? WHERE id=?",(target,now(),cid))
        return read(db,cid)

def register(router,auth,connect):
    @router.post("/marketing/v1/campaigns/{cid}/lifecycle/{action}",dependencies=[Depends(auth)])
    def command(cid:str,action:str,body:Command):
        db=connect()
        try:
            return transition(db,cid,action,body)
        finally:
            db.close()
