"""Publication worker primitives. No external transport is enabled by default."""
import os
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from marketing_campaign_schedule_v1 import schema as schedule_schema
from marketing_campaign_core_v1 import read, now

def schema(db):
    schedule_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_publication_attempt_v1 (
      publication_id TEXT PRIMARY KEY, token TEXT NOT NULL UNIQUE,
      claimed_at TEXT NOT NULL, lease_until TEXT NOT NULL,
      external_id TEXT, error TEXT, finished_at TEXT, account_id TEXT)""")
    if "account_id" not in {r[1] for r in db.execute("PRAGMA table_info(marketing_publication_attempt_v1)")}:
        db.execute("ALTER TABLE marketing_publication_attempt_v1 ADD COLUMN account_id TEXT")

def heartbeat(db, publication_id, token):
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        stamp=now()
        lease=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()
        changed=db.execute("""UPDATE marketing_publication_attempt_v1 SET lease_until=?
          WHERE publication_id=? AND token=? AND finished_at IS NULL AND lease_until>?
          AND EXISTS(SELECT 1 FROM marketing_publication_v1 p WHERE p.id=? AND p.status='PUBLISHING')""",
          (lease,publication_id,token,stamp,publication_id))
        return changed.rowcount==1

def claim(db, supported_platforms):
    if os.getenv("MARKETING_PUBLICATION_LIVE_ENABLED","0") != "1" or not supported_platforms:
        return None
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows=db.execute("""SELECT p.* FROM marketing_publication_v1 p
          JOIN marketing_campaign_v1 c ON c.id=p.campaign_id
          WHERE p.status='SCHEDULED' AND c.status='ACTIVE' AND p.scheduled_utc<=?
          ORDER BY p.scheduled_utc,p.id""",(now(),)).fetchall()
        from marketing_campaign_preflight_v1 import inspect
        readiness={}
        for row in rows:
            p=dict(row)
            if p["platform"] not in supported_platforms or read(db,p["campaign_id"])["product_stale"]:
                continue
            # Check media and content readiness again at claim time. Changes
            # after activation must never turn an approved slot into a send.
            if p["campaign_id"] not in readiness:
                readiness[p["campaign_id"]]=inspect(db,p["campaign_id"])["content_ready"]
            if not readiness[p["campaign_id"]]:
                continue
            token=uuid4().hex
            lease=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat()
            db.execute("INSERT INTO marketing_publication_attempt_v1(publication_id,token,claimed_at,lease_until) VALUES(?,?,?,?)",
                (p["id"],token,now(),lease))
            db.execute("UPDATE marketing_publication_v1 SET status='PUBLISHING' WHERE id=?",(p["id"],))
            return dict(p,token=token)
    return None

def finish(db, publication_id, token, *, external_id=None, error=None, account_id=None):
    if bool(external_id)==bool(error):
        raise ValueError("exactly_one_result_required")
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        changed=db.execute("""UPDATE marketing_publication_attempt_v1 SET external_id=?,error=?,finished_at=?,account_id=?
          WHERE publication_id=? AND token=? AND finished_at IS NULL AND lease_until>?
          AND EXISTS(SELECT 1 FROM marketing_publication_v1 p WHERE p.id=? AND p.status='PUBLISHING')""",
          (external_id,error,now(),account_id,publication_id,token,now(),publication_id))
        if changed.rowcount!=1:
            raise ValueError("invalid_or_finished_claim")
        db.execute("UPDATE marketing_publication_v1 SET status=? WHERE id=? AND status='PUBLISHING'",
          ("PUBLISHED" if external_id else "RECONCILIATION_REQUIRED",publication_id))

def expire(db):
    """Unknown outcomes must never be automatically retried."""
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        changed=db.execute("""UPDATE marketing_publication_v1 SET status='RECONCILIATION_REQUIRED'
          WHERE status='PUBLISHING' AND id IN (SELECT publication_id FROM marketing_publication_attempt_v1
          WHERE finished_at IS NULL AND lease_until<=?)""",(now(),))
        return changed.rowcount
