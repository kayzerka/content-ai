"""Marketing campaign drafts; no external side effects."""
import json
import hashlib
from datetime import date, datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from crm_campaign_funnel_integration_v1 import load_product_knowledge
import stories_sales_method_v1 as stories

class Draft(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    product_ids: list[str] = Field(default_factory=list)
    all_products: bool = False
    audience: str = Field(min_length=1, max_length=2000)
    goal: str = Field(min_length=1, max_length=1000)
    start_date: date
    days: int = Field(ge=1, le=365)
    timezone: str = "Europe/Berlin"
    platforms: list[str] = Field(min_length=1)
    task: str = Field(default="", max_length=10000)
    sales_algorithm: str | None = None
    crm_campaign_id: str | None = None
    story_counts: list[int] | None = None

class Update(BaseModel):
    revision: int = Field(ge=1)
    draft: Draft

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_campaign_v1 (
        id TEXT PRIMARY KEY, draft_json TEXT NOT NULL, product_digest TEXT NOT NULL,
        status TEXT NOT NULL, revision INTEGER NOT NULL, updated_at TEXT NOT NULL)""")

def facts(db, draft):
    stories.bound_campaign(db,draft)
    active = {r[0] for r in db.execute("SELECT id FROM crm_products WHERE active=1")}
    ids = sorted(active if draft.all_products else set(draft.product_ids))
    if not ids or not set(ids) <= active:
        raise HTTPException(422, "inactive_or_missing_product")
    if draft.all_products and draft.product_ids:
        raise HTTPException(422, "ambiguous_product_selection")
    try:
        ZoneInfo(draft.timezone)
    except Exception:
        raise HTTPException(422, "invalid_timezone")
    if not set(draft.platforms) <= {"instagram","facebook","telegram","youtube","tiktok"}:
        raise HTTPException(422, "invalid_platform")
    return [load_product_knowledge(db, pid) for pid in ids]

def digest(products):
    return hashlib.sha256(json.dumps(products, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def now():
    return datetime.now(timezone.utc).isoformat()

def read(db, cid):
    row = db.execute("SELECT * FROM marketing_campaign_v1 WHERE id=?", (cid,)).fetchone()
    if not row:
        raise HTTPException(404, "marketing_campaign_not_found")
    result = dict(row)
    result["draft"] = json.loads(result.pop("draft_json"))
    try:
        result["product_stale"] = digest(facts(db, Draft(**result["draft"]))) != result["product_digest"]
    except HTTPException:
        result["product_stale"] = True
    return result

def _bind_sales(db,cid,draft):
    # Reuse the existing CRM-to-marketing bridge; no outbound action.
    from marketing_funnel_bridge_v1 import schema as bridge_schema
    if not draft.sales_algorithm:
        return
    bridge_schema(db)
    db.execute("DELETE FROM marketing_funnel_mapping_v1 WHERE campaign_id=? AND product_id<>?",(cid,draft.product_ids[0]))
    db.execute("""INSERT INTO marketing_funnel_mapping_v1(campaign_id,product_id,crm_campaign_id,auto_prepare,keyword)
        VALUES(?,?,?,0,'') ON CONFLICT(campaign_id,product_id) DO UPDATE SET crm_campaign_id=excluded.crm_campaign_id""",
        (cid,draft.product_ids[0],draft.crm_campaign_id))

def register(router, auth, connect):
    @router.get("/marketing/v1/sales-algorithms", dependencies=[Depends(auth)])
    def sales_algorithms():
        db=connect()
        try:
            targets=[]
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_marketing_campaign_drafts_v3'").fetchone():
                for row in db.execute("SELECT id,title,product_id,channel,report_json FROM crm_marketing_campaign_drafts_v3 WHERE scenario='first_sale' AND channel IN ('all','instagram')"):
                    r=dict(row);report=json.loads(r.pop("report_json"))
                    if stories.crm_method(report)==stories.KEY:
                        targets.append(dict(r,offer=report.get("sales_offer","")))
            return {"algorithms":[stories.method()],"targets":targets}
        finally: db.close()

    @router.get("/marketing/v1/products", dependencies=[Depends(auth)])
    def products():
        db = connect()
        try:
            return [load_product_knowledge(db, r[0]) for r in db.execute("SELECT id FROM crm_products WHERE active=1 ORDER BY name").fetchall()]
        finally:
            db.close()

    @router.get("/marketing/v1/campaigns", dependencies=[Depends(auth)])
    def campaigns():
        db = connect()
        try:
            schema(db)
            return [read(db, r[0]) for r in db.execute("SELECT id FROM marketing_campaign_v1 ORDER BY updated_at DESC").fetchall()]
        finally:
            db.close()

    @router.post("/marketing/v1/campaigns", dependencies=[Depends(auth)])
    def create(draft: Draft):
        db = connect()
        try:
            with db:
                schema(db)
                products = facts(db, draft)
                cid = uuid4().hex
                db.execute("INSERT INTO marketing_campaign_v1 VALUES(?,?,?,?,?,?)",
                           (cid, draft.model_dump_json(), digest(products), "DRAFT", 1, now()))
                _bind_sales(db,cid,draft)
                return read(db, cid)
        finally:
            db.close()

    @router.put("/marketing/v1/campaigns/{cid}", dependencies=[Depends(auth)])
    def update(cid: str, body: Update):
        db = connect()
        try:
            with db:
                schema(db)
                products = facts(db, body.draft)
                changed = db.execute("""UPDATE marketing_campaign_v1 SET draft_json=?, product_digest=?,
                    revision=revision+1, updated_at=? WHERE id=? AND revision=? AND status='DRAFT'""",
                    (body.draft.model_dump_json(), digest(products), now(), cid, body.revision))
                if changed.rowcount != 1:
                    raise HTTPException(409, "revision_or_state_conflict")
                _bind_sales(db,cid,body.draft)
                return read(db, cid)
        finally:
            db.close()
