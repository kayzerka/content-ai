"""Internal inbox for events verified by platform-specific webhook adapters."""
import hashlib
import json
from uuid import uuid4
from marketing_campaign_analytics_v1 import schema as analytics_schema
from marketing_campaign_core_v1 import now

def schema(db):
    analytics_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_event_v1 (
      id TEXT PRIMARY KEY, platform TEXT NOT NULL, account_id TEXT NOT NULL,
      event_key TEXT NOT NULL, external_post_id TEXT NOT NULL,
      event_type TEXT NOT NULL, actor_id TEXT, publication_id TEXT,
      campaign_id TEXT, product_id TEXT, received_at TEXT NOT NULL,
      status TEXT NOT NULL, comment_text TEXT, UNIQUE(platform,account_id,event_key))""")

    if "comment_text" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_event_v1)")}:
        db.execute("ALTER TABLE marketing_event_v1 ADD COLUMN comment_text TEXT")

def ingest_verified(db, *, platform, account_id, event_key, external_post_id,
                    event_type, actor_id=None, comment_text=None):
    """Call only after adapter signature and account verification.
    Never infer identities from aggregate counts or display names."""
    if not all(isinstance(v,str) and v.strip() for v in
               (platform,account_id,event_key,external_post_id,event_type)):
        raise ValueError("missing_event_identity")
    if event_type not in ("comment","reply","mention","like","share","message","aggregate"):
        raise ValueError("unsupported_event_type")
    if event_type=="aggregate":
        actor_id=None
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        matches=db.execute("""SELECT p.id,p.campaign_id,c.brief_json
          FROM marketing_publication_v1 p
          JOIN marketing_publication_attempt_v1 a ON a.publication_id=p.id
          JOIN marketing_content_v1 c ON c.id=p.content_id
          WHERE p.platform=? AND a.external_id=? AND a.account_id=? AND p.status='PUBLISHED'""",
          (platform,external_post_id,account_id)).fetchall()
        publication_id=campaign_id=product_id=None
        status="UNMATCHED"
        if len(matches)==1:
            publication_id,campaign_id,brief=matches[0]
            product_id=json.loads(brief).get("product_id")
            status="ATTRIBUTED_REVIEW_REQUIRED" if actor_id else "ANALYTICS_ONLY"
        elif len(matches)>1:
            status="AMBIGUOUS"
        db.execute("INSERT OR IGNORE INTO marketing_event_v1(id,platform,account_id,event_key,external_post_id,event_type,actor_id,publication_id,campaign_id,product_id,received_at,status,comment_text) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (uuid4().hex,platform,account_id,event_key,external_post_id,event_type,actor_id,
           publication_id,campaign_id,product_id,now(),status,comment_text[:2200] if event_type in ("comment","message") and isinstance(comment_text,str) else None))
        return dict(db.execute("SELECT * FROM marketing_event_v1 WHERE platform=? AND account_id=? AND event_key=?",
          (platform,account_id,event_key)).fetchone())

def reconcile_unmatched(db, limit=200):
    """Re-attempt attribution after a confirmed publication; never duplicate events."""
    schema(db)
    updated=0
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows=db.execute("""SELECT e.id,e.platform,e.account_id,e.external_post_id,e.actor_id
            FROM marketing_event_v1 e
            WHERE e.status='UNMATCHED' AND EXISTS (
              SELECT 1 FROM marketing_publication_v1 p
              JOIN marketing_publication_attempt_v1 a ON a.publication_id=p.id
              WHERE p.platform=e.platform AND a.external_id=e.external_post_id
              AND a.account_id=e.account_id AND p.status='PUBLISHED'
            )
            ORDER BY e.received_at LIMIT ?""",(limit,)).fetchall()
        for row in rows:
            matches=db.execute("""SELECT p.id,p.campaign_id,c.brief_json
                FROM marketing_publication_v1 p
                JOIN marketing_publication_attempt_v1 a ON a.publication_id=p.id
                JOIN marketing_content_v1 c ON c.id=p.content_id
                WHERE p.platform=? AND a.external_id=? AND a.account_id=? AND p.status='PUBLISHED'""",
                (row["platform"],row["external_post_id"],row["account_id"])).fetchall()
            if not matches:
                continue
            if len(matches)!=1:
                db.execute("UPDATE marketing_event_v1 SET status='AMBIGUOUS' WHERE id=?",(row["id"],))
            else:
                pub,cid,brief=matches[0]
                product=json.loads(brief).get("product_id")
                status="ATTRIBUTED_REVIEW_REQUIRED" if row["actor_id"] else "ANALYTICS_ONLY"
                db.execute("""UPDATE marketing_event_v1 SET publication_id=?,campaign_id=?,
                    product_id=?,status=? WHERE id=? AND status='UNMATCHED'""",
                    (pub,cid,product,status,row["id"]))
            updated+=1
    return updated

def register(router,auth,connect):
    from fastapi import Depends
    from marketing_campaign_core_v1 import read
    @router.get("/marketing/v1/campaigns/{cid}/events",dependencies=[Depends(auth)])
    def events(cid:str):
        db=connect()
        try:
            schema(db)
            read(db,cid)
            return [dict(r) for r in db.execute("""SELECT id,platform,event_type,publication_id,
                campaign_id,product_id,received_at,status FROM marketing_event_v1
                WHERE campaign_id=? ORDER BY received_at DESC LIMIT 1000""",(cid,))]
        finally:
            db.close()
