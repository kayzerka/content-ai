"""Prepare existing CRM funnel candidates; never dispatch or bypass stage_funnel."""
import os
import json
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
    if "trigger_json" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_funnel_mapping_v1)")}:
        db.execute("ALTER TABLE marketing_funnel_mapping_v1 ADD COLUMN trigger_json TEXT")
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

STORY_INTAKE_STATES = frozenset({"PLAN_READY", "REVIEW_REQUIRED", "READY", "SCHEDULED", "ACTIVE"})


def intake_open(db, c):
    if c["product_stale"]:
        return False
    if c["draft"].get("sales_algorithm") != stories.KEY:
        return c["status"] == "ACTIVE"
    return c["status"] in STORY_INTAKE_STATES and bool(db.execute(
        "SELECT 1 FROM marketing_publication_v1 WHERE campaign_id=? AND status='PUBLISHED' AND platform='instagram'",
        (c["id"],)).fetchone())


def require_ready(db, crm_cid, contact_id):
    rows=db.execute("SELECT campaign_id,stage FROM marketing_funnel_candidate_v1 WHERE crm_campaign_id=? AND contact_id=?",(crm_cid,contact_id)).fetchall()
    if not rows:
        raise HTTPException(409,"Контакт не зарахований до цієї воронки.")
    opened=[r for r in rows if intake_open(db,read(db,r[0]))]
    if not opened:
        raise HTTPException(409,"Кампанія призупинена, закрита, продукт змінено або немає підтвердженої публікації.")
    if not any(r[1]=="REQUEST_READY" for r in opened):
        if any(r[1]=="MANUAL_CONTACT_REQUIRED" for r in opened):
            raise HTTPException(409,"Ручна заявка зарахована. Почніть діалог у Direct та синхронізуйте підтверджену відповідь клієнта.")
        raise HTTPException(409,"Контакт зарахований як інтерес; очікується підтверджена заявка.")


def confirm_manual_direct(db, account, actor, mid, stamp, text):
    """Authenticated inbound, not a fabricated Story reply. Explicit + only for unlinked DM."""
    from datetime import datetime, timezone, timedelta
    if not isinstance(text,str) or text.strip() not in ("+","➕") or not mid or not actor.isdigit():
        return False
    try:
        when=datetime.fromisoformat(stamp)
        if when.tzinfo is None or not datetime.now(timezone.utc)-timedelta(hours=24) <= when <= datetime.now(timezone.utc):
            return False
    except (TypeError,ValueError):
        return False
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='marketing_manual_sticker_v1'").fetchone():
        return False
    schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_manual_direct_evidence_v1 (
        account_id TEXT NOT NULL, message_id TEXT NOT NULL, actor_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL, contact_id TEXT NOT NULL, source_event_at TEXT NOT NULL,
        PRIMARY KEY(account_id,message_id))""")
    db.commit()
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows=db.execute("""SELECT DISTINCT x.campaign_id,x.crm_campaign_id,x.contact_id,s.created_at
          FROM marketing_funnel_candidate_v1 x JOIN marketing_manual_sticker_v1 s
          ON x.event_id='manual-sticker:'||s.id AND s.campaign_id=x.campaign_id AND s.crm_campaign_id=x.crm_campaign_id
          JOIN crm_identities i ON i.contact_id=x.contact_id
          WHERE x.stage='MANUAL_CONTACT_REQUIRED' AND s.account_id=? AND i.external_id=?
          AND lower(i.platform) LIKE 'instagram%'""",(account,actor)).fetchall()
        identities=db.execute("SELECT DISTINCT contact_id FROM crm_identities WHERE lower(platform) LIKE 'instagram%' AND external_id=?",(actor,)).fetchall()
        if len(identities)!=1:
            return False
        eligible=[]
        for r in rows:
            campaign=read(db,r[0])
            if (campaign["draft"].get("sales_algorithm")==stories.KEY
                and intake_open(db,campaign) and datetime.fromisoformat(r[3])<=when):
                eligible.append(r)
        if len(eligible)!=1:
            return False
        cid,target,contact,_=eligible[0]
        if not db.execute("INSERT OR IGNORE INTO marketing_manual_direct_evidence_v1 VALUES(?,?,?,?,?,?)",(account,mid,actor,cid,contact,stamp)).rowcount:
            return False
        db.execute("UPDATE marketing_funnel_candidate_v1 SET stage='REQUEST_READY' WHERE campaign_id=? AND crm_campaign_id=? AND contact_id=? AND stage='MANUAL_CONTACT_REQUIRED'",(cid,target,contact))
        return True


def collect(db,cid,automatic=False):
    from crm_instagram_outbox_v1 import _eligible
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        if not intake_open(db,c):
            raise HTTPException(409,"Кампанія не приймає заявки: перевірте статус, актуальність продукту та підтверджені публікації.")
        lecture=c["draft"].get("sales_algorithm")==stories.KEY
        for e in db.execute("""SELECT e.*,m.crm_campaign_id,m.keyword,m.trigger_json,co.brief_json FROM marketing_event_v1 e
          LEFT JOIN marketing_publication_v1 p ON p.id=e.publication_id
          LEFT JOIN marketing_content_v1 co ON co.id=p.content_id
          JOIN marketing_funnel_mapping_v1 m ON m.campaign_id=e.campaign_id AND m.product_id=e.product_id
          WHERE e.campaign_id=? AND e.platform='instagram'
          AND (e.event_type='comment' OR (e.event_type='message' AND (length(trim(m.keyword))>0 OR m.trigger_json IS NOT NULL OR ?=1)) OR (?=1 AND e.event_type IN ('reply','like','referral')))
          AND e.status='ATTRIBUTED_REVIEW_REQUIRED' AND e.actor_id IS NOT NULL
          AND (?=0 OR m.auto_prepare=1)""",(cid,int(lecture),int(lecture),int(automatic))).fetchall():
            from crm_instagram_triggers_v1 import matches_trigger, trace
            if e["trigger_json"] and not matches_trigger(dict(e), json.loads(e["trigger_json"])):
                continue
            if lecture and not e["trigger_json"] and e["event_type"] != "comment":
                role=stories.story_reaction_role(json.loads(e["brief_json"] or "{}"),e["event_type"],e["comment_text"])
                if role not in ("request","review_question"):
                    continue
            elif not keyword_matches(e["keyword"],e["comment_text"]):
                continue
            ids=db.execute("""SELECT DISTINCT i.contact_id FROM crm_identities i
              JOIN crm_contacts c ON c.id=i.contact_id
              WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(e["actor_id"],)).fetchall()
            if len(ids)!=1:
                trace(db, e["id"], e["crm_campaign_id"], "BLOCKED", "identity_missing_or_ambiguous")
                continue
            if not _eligible(e["actor_id"]):
                trace(db, e["id"], e["crm_campaign_id"], "BLOCKED", "recipient_not_allowlisted_manual_contact_required")
                continue
            trace(db, e["id"], e["crm_campaign_id"], "TRIGGER_MATCHED")
            trace(db, e["id"], e["crm_campaign_id"], "CONTACT_IDENTIFIED")
            existing=db.execute("SELECT stage FROM marketing_funnel_candidate_v1 WHERE campaign_id=? AND crm_campaign_id=? AND contact_id=?",(cid,e["crm_campaign_id"],ids[0][0])).fetchone()
            if existing and existing[0]=="MANUAL_CONTACT_REQUIRED":
                # Manual enrollment requires an actual, recent inbound DM, not a referral or comment.
                from datetime import datetime, timezone, timedelta
                if e["event_type"]!="message" or not e["source_event_at"]:
                    continue
                try:
                    stamp=datetime.fromisoformat(e["source_event_at"])
                    if not datetime.now(timezone.utc)-timedelta(hours=24)<=stamp<=datetime.now(timezone.utc):
                        continue
                except (ValueError,TypeError):
                    continue
            db.execute("""INSERT INTO marketing_funnel_candidate_v1
                (event_id,campaign_id,crm_campaign_id,contact_id,created_at,stage)
                VALUES(?,?,?,?,?,'REQUEST_READY')
                ON CONFLICT(campaign_id,crm_campaign_id,contact_id) DO UPDATE SET
                    event_id=excluded.event_id,stage='REQUEST_READY'
                WHERE marketing_funnel_candidate_v1.stage IN ('WAITING_FOR_REQUEST','MANUAL_CONTACT_REQUIRED')""",
                (e["id"],cid,e["crm_campaign_id"],ids[0][0],now()))
            trace(db, e["id"], e["crm_campaign_id"], "FUNNEL_ENROLLED")
        return candidates(db,cid)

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
                "PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE"):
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
    from crm_instagram_triggers_v1 import register as register_triggers
    register_triggers(router, auth, connect)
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
                db.execute("INSERT INTO marketing_funnel_mapping_v1(campaign_id,product_id,crm_campaign_id,auto_prepare,keyword) VALUES(?,?,?,?,?) ON CONFLICT(campaign_id,product_id) DO UPDATE SET crm_campaign_id=excluded.crm_campaign_id,auto_prepare=excluded.auto_prepare,keyword=excluded.keyword",(cid,body.product_id,body.crm_campaign_id,int(body.auto_prepare),body.keyword.strip()))
                # Legacy publication-center controls edit the same trigger, not a second configuration.
                config=db.execute("SELECT trigger_json FROM marketing_funnel_mapping_v1 WHERE campaign_id=? AND product_id=?",(cid,body.product_id)).fetchone()[0]
                if config:
                    trigger=json.loads(config)
                    trigger.update(keywords=body.keyword.strip(),auto_prepare=body.auto_prepare)
                    db.execute("UPDATE marketing_funnel_mapping_v1 SET trigger_json=? WHERE campaign_id=? AND product_id=?",(json.dumps(trigger),cid,body.product_id))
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
            if intake_open(db,c):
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
            if intake_open(db,c):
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
          WHERE m.auto_prepare=1 AND c.status IN ('PLAN_READY','REVIEW_REQUIRED','READY','SCHEDULED','ACTIVE')""")]
        db.commit()
        for cid in ids:
            try:
                enroll_interest(db,cid)
                collect(db,cid,automatic=True)
            except Exception as exc:
                logging.getLogger(__name__).warning("Funnel candidate preparation: %s",type(exc).__name__)
        from crm_instagram_triggers_v1 import prepare_candidates
        prepare_candidates(db)
    finally:
        db.close()
