"""Internal registry: only trusted studio/storage integration may register assets."""
import re
from urllib.parse import urlsplit
from marketing_media_links_v1 import schema as reference_schema
from marketing_campaign_content_v1 import get
from marketing_campaign_core_v1 import read, now
from stories_sales_method_v1 import rolling, task_locked

def schema(db):
    reference_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_verified_asset_v1 (
      content_id TEXT NOT NULL, revision INTEGER NOT NULL, asset_id TEXT NOT NULL,
      studio_job_id TEXT NOT NULL, kind TEXT NOT NULL, url TEXT NOT NULL,
      sha256 TEXT NOT NULL, verified_at TEXT NOT NULL,
      PRIMARY KEY(content_id,revision,asset_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_selected_asset_v1 (
      content_id TEXT NOT NULL, revision INTEGER NOT NULL, asset_id TEXT NOT NULL,
      selected_at TEXT NOT NULL, PRIMARY KEY(content_id,revision))""")

def register_verified(db,cid,tid,revision,asset_id,studio_job_id,kind,url,sha256):
    """Caller must verify actual stored bytes, job ownership and immutable public URL."""
    parsed=urlsplit(url)
    if kind not in ("image","video") or parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password or not re.fullmatch(r"[a-f0-9]{64}",sha256):
        raise ValueError("invalid_asset_metadata")
    schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        t=get(db,cid,tid)
        if c["product_stale"] or (c["status"]!="REVIEW_REQUIRED" and not rolling(c)) or (rolling(c) and task_locked(db,tid)) or t.get("existing_story") or t["status"]!="REVIEW_REQUIRED" or t["revision"]!=revision:
            raise ValueError("asset_revision_or_state_conflict")
        ref=db.execute("""SELECT 1 FROM marketing_media_reference_v1
          WHERE content_id=? AND revision=? AND asset_id=? AND studio_job_id=? AND kind=?""",
          (tid,revision,asset_id,studio_job_id,kind)).fetchone()
        if not ref:
            raise ValueError("asset_reference_missing")
        old=db.execute("""SELECT studio_job_id,kind,url,sha256 FROM marketing_verified_asset_v1
          WHERE content_id=? AND revision=? AND asset_id=?""",(tid,revision,asset_id)).fetchone()
        if old and tuple(old)!=(studio_job_id,kind,url,sha256):
            raise ValueError("immutable_asset_conflict")
        db.execute("INSERT OR IGNORE INTO marketing_verified_asset_v1 VALUES(?,?,?,?,?,?,?,?)",
          (tid,revision,asset_id,studio_job_id,kind,url,sha256,now()))

def resolver(connect):
    def resolve(tid,revision):
        db=connect()
        try:
            schema(db)
            rows=db.execute("""SELECT a.* FROM marketing_verified_asset_v1 a
              JOIN marketing_content_v1 t ON t.id=a.content_id AND t.revision=a.revision
              WHERE a.content_id=? AND a.revision=? AND a.kind IN ('image','video') AND t.status='APPROVED'""",(tid,revision)).fetchall()
            selected=db.execute("SELECT asset_id FROM marketing_selected_asset_v1 WHERE content_id=? AND revision=?",(tid,revision)).fetchone()
            if selected:
                matches=[r for r in rows if r["asset_id"]==selected[0]]
                return dict(matches[0],verified=True) if len(matches)==1 else None
            return dict(rows[0],verified=True) if len(rows)==1 else None
        finally:
            db.close()
    return resolve
