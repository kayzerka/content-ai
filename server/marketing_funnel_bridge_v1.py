"""Prepare existing CRM funnel candidates; never dispatch or bypass stage_funnel."""
import os
import logging
import unicodedata
import re
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from marketing_campaign_events_v1 import schema as event_schema
from marketing_campaign_core_v1 import read, now
import stories_sales_method_v1 as stories

class Mapping(BaseModel):
    product_id: str
    crm_campaign_id: str
    auto_prepare: bool = False
    keyword: str = Field(default='', max_length=100)

def schema(db):
    event_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_funnel_mapping_v1 (
        campaign_id TEXT NOT NULL, product_id TEXT NOT NULL, crm_campaign_id TEXT NOT NULL,
        PRIMARY KEY(campaign_id,product_id))""")
    if "auto_prepare" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_funnel_mapping_v1)")}:
        db.execute("ALTER TABLE marketing_funnel_mapping_v1 ADD COLUMN auto_prepare INTEGER NOT NULL DEFAULT 0")
    if "keyword" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_funnel_mapping_v1)")}:
        db.execute("ALTER TABLE marketing_funnel_mapping_v1 ADD COLUMN keyword TEXT NOT NULL DEFAULT ''")
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_funnel_candidate_v1 (
        event_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, crm_campaign_id TEXT NOT NULL,
        contact_id TEXT NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(campaign_id,crm_campaign_id,contact_id))""")
    if "stage" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_funnel_candidate_v1)")}:
        db.execute("ALTER TABLE marketing_funnel_candidate_v1 ADD COLUMN stage TEXT NOT NULL DEFAULT 'REQUEST_READY'")
    if "interest_event_id" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_funnel_candidate_v1)")}:
        db.execute("ALTER TABLE marketing_funnel_candidate_v1 ADD COLUMN interest_event_id TEXT")

def keyword_matches(keyword, comment):
    """Unicode-aware, case-insensitive full-phrase matching; no substring triggers."""
    raw = keyword.strip()
    if not raw:
        return True
    if not isinstance(comment, str):
        return False
    keys = [unicodedata.normalize("NFKC", k).casefold().strip()
            for k in raw.split(",") if k.strip()]
    if not keys:
        return False
    content = unicodedata.normalize("NFKC", comment).casefold()
    return any(re.search(r"(?<!\w)" + re.escape(key) + r"(?!\w)", content) is not None
               for key in keys)

def collect(db,cid,automatic=False):
    from crm_instagram_outbox_v1 import _eligible
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        if c["status"]!="ACTIVE" or c["product_stale"]:
            raise HTTPException(409,"campaign_not_active_or_stale")
        lecture=c["draft"].get("sales_algorithm")==stories.KEY
        for e in db.execute("""SELECT e.*,m.crm_campaign_id,m.keyword,co.brief_json FROM marketing_event_v1 e
          LEFT JOIN marketing_publication_v1 p ON p.id=e.publication_id
          LEFT JOIN marketing_content_v1 co ON co.id=p.content_id
          JOIN marketing_funnel_mapping_v1 m ON m.campaign_id=e.campaign_id AND m.product_id=e.product_id
          WHERE e.campaign_id=? AND e.platform='instagram'
          AND (e.event_type='comment' OR (e.event_type='message' AND (length(trim(m.keyword))>0 OR ?=1)) OR (?=1 AND e.event_type IN ('reply','like','referral')))
          AND e.status='ATTRIBUTED_REVIEW_REQUIRED' AND e.actor_id IS NOT NULL
          AND (?=0 OR m.auto_prepare=1)""",(cid,int(lecture),int(lecture),int(automatic))).fetchall():
            if lecture:
                import json
                role=stories.story_reaction_role(json.loads(e["brief_json"] or "{}"),e["event_type"],e["comment_text"])
                if role not in ("request","review_question"):
                    continue
            elif not keyword_matches(e["keyword"],e["comment_text"]):
                continue
            ids=db.execute("""SELECT DISTINCT i.contact_id FROM crm_identities i
              JOIN crm_contacts c ON c.id=i.contact_id
              WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(e["actor_id"],)).fetchall()
            if len(ids)!=1 or not _eligible(e["actor_id"]):
                continue
            db.execute("""INSERT INTO marketing_funnel_candidate_v1
                (event_id,campaign_id,crm_campaign_id,contact_id,created_at,stage)
                VALUES(?,?,?,?,?,'REQUEST_READY')
                ON CONFLICT(campaign_id,crm_campaign_id,contact_id) DO UPDATE SET
                    event_id=excluded.event_id,stage='REQUEST_READY'
                WHERE marketing_funnel_candidate_v1.stage IN ('WAITING_FOR_REQUEST','MANUAL_CONTACT_REQUIRED')""",
                (e["id"],cid,e["crm_campaign_id"],ids[0][0],now()))
        return candidates(db,cid)

def verified_test_request(db,cid,actor,media):
    """Single-recipient test uses only an actual, recent, media-linked inbound plus."""
    import json
    from datetime import datetime,timezone,timedelta
    from crm_instagram_outbox_v1 import _eligible
    c=read(db,cid)
    if c["draft"].get("sales_algorithm")!=stories.KEY or c["product_stale"] or c["status"] not in (
        "REVIEW_REQUIRED","PLAN_READY","READY","SCHEDULED","ACTIVE"):
        raise HTTPException(409,"stories_test_campaign_not_ready")
    if not actor.isdigit() or not media.isdigit() or not _eligible(actor):
        raise HTTPException(409,"instagram_recipient_not_in_allowlist")
    rows=db.execute("""SELECT e.id,e.source_event_at,e.comment_text,co.brief_json,p.scheduled_utc,m.crm_campaign_id
        FROM marketing_event_v1 e
        JOIN marketing_publication_v1 p ON p.id=e.publication_id
        JOIN marketing_content_v1 co ON co.id=p.content_id
        JOIN marketing_funnel_mapping_v1 m ON m.campaign_id=e.campaign_id AND m.product_id=e.product_id
        WHERE e.campaign_id=? AND e.platform='instagram' AND e.actor_id=?
        AND e.external_post_id=? AND e.event_type='message'
        AND e.status='ATTRIBUTED_REVIEW_REQUIRED' AND p.status='PUBLISHED'
        ORDER BY e.source_event_at DESC""",(cid,actor,media)).fetchall()
    current=datetime.now(timezone.utc)
    for row in rows:
        if row["crm_campaign_id"]!=c["draft"].get("crm_campaign_id") or stories.story_reaction_role(
                json.loads(row["brief_json"]),"message",row["comment_text"])!="request":
            continue
        try:
            stamp=datetime.fromisoformat((row["source_event_at"] or "").replace("Z","+00:00"))
            published=datetime.fromisoformat(row["scheduled_utc"].replace("Z","+00:00"))
            if not (published<=stamp<=current and current-stamp<timedelta(hours=24)):
                continue
        except (ValueError,TypeError):
            continue
        return row
    raise HTTPException(409,"verified_recent_story_plus_required")


class TestRecipient(BaseModel):
    actor_id: str = Field(pattern=r"^[0-9]+$",max_length=100)
    media_id: str = Field(pattern=r"^[0-9]+$",max_length=100)
    confirm: bool = False


def prepare_single_test(db,cid,body):
    if not body.confirm:
        raise HTTPException(422,"explicit_confirmation_required")
    schema(db)
    db.commit()
    with db:
        db.execute("BEGIN IMMEDIATE")
        row=verified_test_request(db,cid,body.actor_id,body.media_id)
        ids=db.execute("""SELECT DISTINCT c.id FROM crm_contacts c JOIN crm_identities i ON i.contact_id=c.id
            WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(body.actor_id,)).fetchall()
        if len(ids)!=1:
            raise HTTPException(409,"instagram_identity_missing_or_ambiguous")
        contact=ids[0][0]
        db.execute("""INSERT INTO marketing_funnel_candidate_v1
            (event_id,campaign_id,crm_campaign_id,contact_id,created_at,stage)
            VALUES(?,?,?,?,?,'REQUEST_READY')
            ON CONFLICT(campaign_id,crm_campaign_id,contact_id) DO UPDATE SET
            event_id=excluded.event_id,stage='REQUEST_READY'""",
            (row["id"],cid,row["crm_campaign_id"],contact,now()))
        candidate=next(x for x in candidates(db,cid) if x["contact_id"]==contact and x["crm_campaign_id"]==row["crm_campaign_id"])
        return dict(candidate,actor_id=body.actor_id,media_id=body.media_id,stories_test_campaign_id=cid,outbound=False)


def interested_contacts(db,cid):
    """Deduplicate verified day-zero fire replies; interest is not a purchase request."""
    import json
    from collections import defaultdict
    grouped = defaultdict(list)
    for row in db.execute("""SELECT e.actor_id,e.comment_text,e.source_event_at,co.brief_json
        FROM marketing_event_v1 e
        JOIN marketing_publication_v1 p ON p.id=e.publication_id
        JOIN marketing_content_v1 co ON co.id=p.content_id
        WHERE e.campaign_id=? AND e.platform='instagram'
        AND e.status='ATTRIBUTED_REVIEW_REQUIRED' AND e.event_type='message'
        AND e.actor_id IS NOT NULL""",(cid,)):
        if (json.loads(row["brief_json"]).get("campaign_day")==0
                and (row["comment_text"] or "").strip()=="🔥"):
            grouped[row["actor_id"]].append(row["source_event_at"])
    has_identities=bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='crm_identities'").fetchone())
    result=[]
    for actor,stamps in grouped.items():
        ids=db.execute("""SELECT DISTINCT contact_id FROM crm_identities
            WHERE lower(platform) LIKE 'instagram%' AND external_id=?""",(actor,)).fetchall() if has_identities else []
        result.append({"actor_id":actor,"contact_id":ids[0][0] if len(ids)==1 else None,
            "reaction_count":len(stamps),"last_reply_at":max((s for s in stamps if s),default=None),
            "status":"INTEREST_ONLY" if len(ids)==1 else "IDENTITY_REVIEW_REQUIRED"})
    return sorted(result,key=lambda r:r["actor_id"])


def enroll_interest(db,cid):
    """Persist day-zero interest in the existing funnel candidate registry.
    No funnel job, consent flag, send permission or run approval is created."""
    import json
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        draft=c["draft"]
        if draft.get("sales_algorithm")!=stories.KEY or c["product_stale"] or c["status"] not in (
                "PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE","PAUSED"):
            return {"enrolled":0,"waiting":0,"unresolved":0}
        target=draft.get("crm_campaign_id")
        product=draft["product_ids"][0]
        if not db.execute("""SELECT 1 FROM marketing_funnel_mapping_v1
                WHERE campaign_id=? AND product_id=? AND crm_campaign_id=?""",(cid,product,target)).fetchone():
            raise HTTPException(409,"stories_funnel_mapping_missing")
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        unresolved=set()
        added=0
        events=db.execute("""SELECT e.id,e.actor_id,e.comment_text,co.brief_json
            FROM marketing_event_v1 e
            JOIN marketing_publication_v1 p ON p.id=e.publication_id
            JOIN marketing_content_v1 co ON co.id=p.content_id
            WHERE e.campaign_id=? AND e.product_id=? AND e.platform='instagram'
            AND e.event_type='message' AND e.status='ATTRIBUTED_REVIEW_REQUIRED'
            AND e.actor_id IS NOT NULL ORDER BY e.received_at,e.id""",(cid,product)).fetchall()
        for e in events:
            if json.loads(e["brief_json"]).get("campaign_day")!=0 or (e["comment_text"] or "").strip()!="🔥":
                continue
            ids=db.execute("""SELECT DISTINCT c.id FROM crm_identities i JOIN crm_contacts c ON c.id=i.contact_id
                WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(e["actor_id"],)).fetchall() if {"crm_identities","crm_contacts"} <= tables else []
            if len(ids)!=1:
                unresolved.add(e["actor_id"])
                continue
            contact=ids[0][0]
            inserted=db.execute("""INSERT OR IGNORE INTO marketing_funnel_candidate_v1
                (event_id,campaign_id,crm_campaign_id,contact_id,created_at,stage,interest_event_id)
                VALUES(?,?,?,?,?,'WAITING_FOR_REQUEST',?)""",(e["id"],cid,target,contact,now(),e["id"]))
            added+=inserted.rowcount
            db.execute("""UPDATE marketing_funnel_candidate_v1 SET interest_event_id=COALESCE(interest_event_id,?)
                WHERE campaign_id=? AND crm_campaign_id=? AND contact_id=?""",(e["id"],cid,target,contact))
        waiting=db.execute("""SELECT COUNT(*) FROM marketing_funnel_candidate_v1
            WHERE campaign_id=? AND crm_campaign_id=? AND stage='WAITING_FOR_REQUEST'""",(cid,target)).fetchone()[0]
        return {"enrolled":added,"waiting":waiting,"unresolved":len(unresolved)}


def waiting_contacts(db,cid):
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "crm_contacts" not in tables:
        return []
    columns={r[1] for r in db.execute("PRAGMA table_info(crm_contacts)")}
    name="c.display_name" if "display_name" in columns else "NULL"
    return [dict(r) for r in db.execute(f"""SELECT x.contact_id,x.crm_campaign_id,x.stage,x.created_at,
        {name} AS display_name,e.actor_id,e.source_event_at
        FROM marketing_funnel_candidate_v1 x JOIN crm_contacts c ON c.id=x.contact_id
        JOIN marketing_event_v1 e ON e.id=x.interest_event_id
        WHERE x.campaign_id=? AND x.stage='WAITING_FOR_REQUEST' ORDER BY x.created_at""",(cid,))]


def candidates(db,cid):
    return [dict(r) for r in db.execute("""SELECT x.*,d.updated_at AS expected_updated_at
      FROM marketing_funnel_candidate_v1 x JOIN crm_marketing_campaign_drafts_v3 d ON d.id=x.crm_campaign_id
      JOIN crm_contacts c ON c.id=x.contact_id WHERE x.campaign_id=? AND x.stage='REQUEST_READY' ORDER BY x.created_at""",(cid,))]

def register(router,auth,connect):
    @router.post("/marketing/v1/campaigns/{cid}/funnel-test-recipient",dependencies=[Depends(auth)])
    def test_recipient(cid:str,body:TestRecipient):
        db=connect()
        try: return prepare_single_test(db,cid,body)
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/funnel-mapping",dependencies=[Depends(auth)])
    def list_mapping(cid:str):
        db=connect()
        try:
            schema(db)
            c=read(db,cid)
            columns={r[1] for r in db.execute("PRAGMA table_info(crm_marketing_campaign_drafts_v3)")}
            title_expr="title" if "title" in columns else "NULL AS title"
            targets=[dict(r) for r in db.execute(
                f"SELECT id,product_id,channel,{title_expr} FROM crm_marketing_campaign_drafts_v3 WHERE channel IN ('instagram','all') ORDER BY title COLLATE NOCASE,id")]
            if not c["draft"]["all_products"]:
                targets=[t for t in targets if t["product_id"] in c["draft"]["product_ids"]]
            from marketing_story_import_v1 import manual_sticker_contacts
            manual=manual_sticker_contacts(db,cid) if c["draft"].get("sales_algorithm")==stories.KEY else []
            return {"manual_stickers":manual,"targets":targets,"mappings":[dict(r) for r in db.execute("SELECT * FROM marketing_funnel_mapping_v1 WHERE campaign_id=?",(cid,))],"candidates":candidates(db,cid),"interested":interested_contacts(db,cid) if c["draft"].get("sales_algorithm")==stories.KEY else [],"waiting":waiting_contacts(db,cid) if c["draft"].get("sales_algorithm")==stories.KEY else []}
        finally: db.close()

    @router.put("/marketing/v1/campaigns/{cid}/funnel-mapping",dependencies=[Depends(auth)])
    def mapping(cid:str,body:Mapping):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                target=db.execute("SELECT product_id,channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?",(body.crm_campaign_id,)).fetchone()
                if c["draft"].get("sales_algorithm")==stories.KEY and body.crm_campaign_id!=c["draft"].get("crm_campaign_id"):
                    raise HTTPException(422,"Воронка має відповідати затвердженому зв’язку контент-плану.")
                if not target or target[0]!=body.product_id or target[1] not in ("instagram","all"):
                    raise HTTPException(422,"incompatible_crm_campaign")
                if not c["draft"]["all_products"] and body.product_id not in c["draft"]["product_ids"]:
                    raise HTTPException(422,"product_outside_campaign")
                old=db.execute("SELECT crm_campaign_id,auto_prepare,keyword FROM marketing_funnel_mapping_v1 WHERE campaign_id=? AND product_id=?",(cid,body.product_id)).fetchone()
                if old and tuple(old)!=(body.crm_campaign_id,int(body.auto_prepare),body.keyword.strip()):
                    db.execute("""DELETE FROM marketing_funnel_candidate_v1 WHERE campaign_id=?
                      AND event_id IN (SELECT id FROM marketing_event_v1 WHERE campaign_id=? AND product_id=?)""",
                      (cid,cid,body.product_id))
                db.execute("INSERT INTO marketing_funnel_mapping_v1(campaign_id,product_id,crm_campaign_id,auto_prepare,keyword) VALUES(?,?,?,?,?) ON CONFLICT(campaign_id,product_id) DO UPDATE SET crm_campaign_id=excluded.crm_campaign_id,auto_prepare=excluded.auto_prepare,keyword=excluded.keyword",(cid,body.product_id,body.crm_campaign_id,int(body.auto_prepare),body.keyword.strip()))
                return {"mapped":True,"outbound":False}
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/funnel-interest/direct",dependencies=[Depends(auth)])
    def recover_direct(cid:str, after:str="", offset:int=0):
        from marketing_meta_bridge_v1 import recover_direct_page
        if offset<0 or offset>25 or len(after)>2048:
            raise HTTPException(422,"invalid_direct_cursor")
        db=connect()
        try:
            result=recover_direct_page(db,cid,after,offset)
            c=read(db,cid)
            if c["status"]=="ACTIVE" and not c["product_stale"]:
                collect(db,cid)
            return result
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/funnel-interest/sync",dependencies=[Depends(auth)])
    def sync_interest(cid:str):
        from marketing_meta_bridge_v1 import replay
        from marketing_campaign_events_v1 import reconcile_unmatched
        db=connect()
        try:
            if read(db,cid)["draft"].get("sales_algorithm")!=stories.KEY:
                raise HTTPException(422,"stories_method_required")
            archive=replay(db,manual=True)
            reconciled=reconcile_unmatched(db)
            result=enroll_interest(db,cid)
            c=read(db,cid)
            if c["status"]=="ACTIVE" and not c["product_stale"]:
                collect(db,cid)
            return dict(result,archive=archive,reconciled=reconciled,outbound=False)
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/funnel-candidates",dependencies=[Depends(auth)])
    def prepare(cid:str):
        db=connect()
        try:
            interest=enroll_interest(db,cid)
            return {"candidates":collect(db,cid),"interest":interest,"approval_required":True,"outbound":False}
        finally: db.close()

def collect_automatic(connect):
    if os.getenv("MARKETING_FUNNEL_AUTO_PREPARE_ENABLED","0")!="1":
        return
    db=connect()
    try:
        schema(db)
        ids=[r[0] for r in db.execute("""SELECT DISTINCT m.campaign_id FROM marketing_funnel_mapping_v1 m
          JOIN marketing_campaign_v1 c ON c.id=m.campaign_id
          WHERE m.auto_prepare=1 AND c.status='ACTIVE'""")]
        db.commit()
        for cid in ids:
            try:
                enroll_interest(db,cid)
                collect(db,cid,automatic=True)
            except Exception as exc:
                logging.getLogger(__name__).warning("Funnel candidate preparation: %s",type(exc).__name__)
    finally:
        db.close()
