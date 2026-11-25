"""Prepare existing CRM funnel candidates; never dispatch or bypass stage_funnel."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel
from marketing_campaign_events_v1 import schema as event_schema
from marketing_campaign_core_v1 import read, now

class Mapping(BaseModel):
    product_id: str
    crm_campaign_id: str

def schema(db):
    event_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_funnel_mapping_v1 (
        campaign_id TEXT NOT NULL, product_id TEXT NOT NULL, crm_campaign_id TEXT NOT NULL,
        PRIMARY KEY(campaign_id,product_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_funnel_candidate_v1 (
        event_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, crm_campaign_id TEXT NOT NULL,
        contact_id TEXT NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(campaign_id,crm_campaign_id,contact_id))""")

def collect(db,cid):
    from crm_instagram_outbox_v1 import _eligible
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        if c["status"]!="ACTIVE" or c["product_stale"]:
            raise HTTPException(409,"campaign_not_active_or_stale")
        for e in db.execute("""SELECT e.*,m.crm_campaign_id FROM marketing_event_v1 e
          JOIN marketing_funnel_mapping_v1 m ON m.campaign_id=e.campaign_id AND m.product_id=e.product_id
          WHERE e.campaign_id=? AND e.platform='instagram' AND e.event_type='comment'
          AND e.status='ATTRIBUTED_REVIEW_REQUIRED' AND e.actor_id IS NOT NULL""",(cid,)).fetchall():
            ids=db.execute("""SELECT DISTINCT i.contact_id FROM crm_identities i
              JOIN crm_contacts c ON c.id=i.contact_id
              WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(e["actor_id"],)).fetchall()
            if len(ids)!=1 or not _eligible(e["actor_id"]):
                continue
            db.execute("INSERT OR IGNORE INTO marketing_funnel_candidate_v1 VALUES(?,?,?,?,?)",
                (e["id"],cid,e["crm_campaign_id"],ids[0][0],now()))
        return candidates(db,cid)

def candidates(db,cid):
    return [dict(r) for r in db.execute("""SELECT x.*,d.updated_at AS expected_updated_at
      FROM marketing_funnel_candidate_v1 x JOIN crm_marketing_campaign_drafts_v3 d ON d.id=x.crm_campaign_id
      JOIN crm_contacts c ON c.id=x.contact_id WHERE x.campaign_id=? ORDER BY x.created_at""",(cid,))]

def register(router,auth,connect):
    @router.put("/marketing/v1/campaigns/{cid}/funnel-mapping",dependencies=[Depends(auth)])
    def mapping(cid:str,body:Mapping):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                target=db.execute("SELECT product_id,channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?",(body.crm_campaign_id,)).fetchone()
                if not target or target[0]!=body.product_id or target[1] not in ("instagram","all"):
                    raise HTTPException(422,"incompatible_crm_campaign")
                if not c["draft"]["all_products"] and body.product_id not in c["draft"]["product_ids"]:
                    raise HTTPException(422,"product_outside_campaign")
                db.execute("INSERT INTO marketing_funnel_mapping_v1 VALUES(?,?,?) ON CONFLICT(campaign_id,product_id) DO UPDATE SET crm_campaign_id=excluded.crm_campaign_id",(cid,body.product_id,body.crm_campaign_id))
                return {"mapped":True,"outbound":False}
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/funnel-candidates",dependencies=[Depends(auth)])
    def prepare(cid:str):
        db=connect()
        try:
            return {"candidates":collect(db,cid),"approval_required":True,"outbound":False}
        finally: db.close()
