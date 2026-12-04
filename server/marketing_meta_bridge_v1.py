"""Independent replay cursor over the existing signed Meta archive.
Only explicit Instagram comment IDs and media IDs are accepted.
No messaging or CRM enrollment is performed here.
"""
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit
from fastapi import HTTPException

RENDER_BASE = "https://content-ai-ps1k.onrender.com"

def gateway_get(path, params=None):
    """Mac uses only the existing authenticated Render bridge; no Meta tokens or cloud DB."""
    token = os.getenv("META_QUEUE_SYNC_TOKEN", "").strip()
    if not token:
        raise HTTPException(503, "META_QUEUE_SYNC_TOKEN не налаштовано.")
    import requests
    try:
        response = requests.get(RENDER_BASE + path, params=params or {},
            headers={"Authorization": "Bearer " + token}, timeout=40)
        payload = response.json()
    except (requests.RequestException, ValueError):
        raise HTTPException(502, "Render gateway недоступний.") from None
    if not response.ok or not isinstance(payload, dict):
        raise HTTPException(502, f"Render gateway HTTP {response.status_code}")
    return payload

def history_batch(after_id=0, limit=100):
    return gateway_get("/api/meta-queue/history", {"after_id":after_id,"limit":limit})

def _timestamp(value):
    try:
        return datetime.fromtimestamp(float(value)/1000, tz=timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        return None

def safe_story_url(value):
    if not isinstance(value, str) or len(value) > 8192:
        return None
    try:
        p = urlsplit(value)
        host = (p.hostname or "").lower()
        if (p.scheme == "https" and not p.username and not p.password
            and p.port in (None, 443) and (host == "lookaside.fbsbx.com" or any(host == d or host.endswith("." + d)
                for d in ("cdninstagram.com", "fbcdn.net")))):
            return value
    except ValueError:
        pass
    return None

def safe_story_permalink(value):
    import re
    if not isinstance(value, str):
        return None
    try:
        p = urlsplit(value)
        if (p.scheme == "https" and p.hostname in ("instagram.com", "www.instagram.com")
            and not p.username and not p.password and p.port in (None, 443)
            and re.fullmatch(r"/stories/[A-Za-z0-9._]+/[0-9]+/?", p.path)):
            return p._replace(query="", fragment="").geturl()
    except ValueError:
        pass
    return None

from marketing_campaign_events_v1 import ingest_verified, schema

def normalize(payload, allowed_accounts):
    if payload.get("object")!="instagram":
        return
    for entry in payload.get("entry",[]):
        account=str(entry.get("id") or "")
        if account not in allowed_accounts:
            continue
        # Only explicit media-linked inbound replies can be attributed.
        for event in entry.get("messaging", []):
            message=event.get("message") or {}
            sender=str((event.get("sender") or {}).get("id") or "")
            recipient=str((event.get("recipient") or {}).get("id") or "")
            mid=str(message.get("mid") or "")
            media=str((message.get("reply_to") or {}).get("story", {}).get("id") or "")
            if recipient!=account or not sender or sender==account or not mid or not media or message.get("is_echo"):
                continue
            yield dict(platform="instagram",account_id=account,event_key="message:"+mid,
                       external_post_id=media,event_type="message",actor_id=sender,
                       comment_text=message.get("text"), source_event_at=_timestamp(event.get("timestamp")),
                       source_story_url=safe_story_url((message.get("reply_to") or {}).get("story", {}).get("url")),
                       source_story_permalink=safe_story_permalink((message.get("reply_to") or {}).get("story", {}).get("url")))
        for change in entry.get("changes",[]):
            if change.get("field")!="comments":
                continue
            value=change.get("value") or {}
            comment=str(value.get("id") or "")
            media=str((value.get("media") or {}).get("id") or "")
            actor=str((value.get("from") or {}).get("id") or "")
            if not comment or not media:
                continue
            yield dict(platform="instagram",account_id=account,event_key="comment:"+comment,
                       external_post_id=media,event_type="comment",actor_id=actor or None,comment_text=value.get("text"))

def replay(db, limit=100, *, manual=False):
    if not manual and os.getenv("MARKETING_META_BRIDGE_ENABLED","0")!="1":
        return {"enabled":False,"processed":0}
    accounts={s.strip() for s in os.getenv("MARKETING_META_ACCOUNT_IDS","").split(",") if s.strip()}
    if not accounts:
        account = os.getenv("IG_USER_ID", "").strip()
        if account.isdigit():
            accounts = {account}
    if not accounts:
        raise HTTPException(503, "Instagram account allowlist не налаштовано.")
    schema(db)
    db.execute("CREATE TABLE IF NOT EXISTS marketing_meta_cursor_v1 (id INTEGER PRIMARY KEY CHECK(id=1), after_id INTEGER NOT NULL)")
    db.execute("INSERT OR IGNORE INTO marketing_meta_cursor_v1 VALUES(1,0)")
    # One-time independent replay to recover historical preview metadata; event IDs deduplicate.
    db.execute("CREATE TABLE IF NOT EXISTS marketing_meta_preview_cursor_v2 (id INTEGER PRIMARY KEY CHECK(id=1), after_id INTEGER NOT NULL)")
    db.execute("INSERT OR IGNORE INTO marketing_meta_preview_cursor_v2 VALUES(1,0)")
    db.commit()
    cursor=db.execute("SELECT after_id FROM marketing_meta_preview_cursor_v2 WHERE id=1").fetchone()[0]
    batch=history_batch(after_id=cursor,limit=limit)
    rows = batch.get("events")
    if not isinstance(rows, list) or type(batch.get("has_more")) is not bool:
        raise HTTPException(502,"Render archive response invalid")
    last = cursor
    count = 0
    replies = 0
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= last or not isinstance(row.get("payload"),dict):
            raise HTTPException(502,"Render archive cursor or event invalid")
        for event in normalize(row["payload"],accounts):
            stamp = event.pop("source_event_at", None)
            url = event.pop("source_story_url", None)
            permalink = event.pop("source_story_permalink", None)
            saved = ingest_verified(db,**event)
            if stamp or url or permalink:
                with db:
                    db.execute("UPDATE marketing_event_v1 SET source_event_at=COALESCE(source_event_at,?),source_story_url=COALESCE(?,source_story_url),source_story_permalink=COALESCE(?,source_story_permalink) WHERE id=?",(stamp,url,permalink,saved["id"]))
            count += 1
            replies += int(event["event_type"] == "message")
        with db:
            db.execute("UPDATE marketing_meta_cursor_v1 SET after_id=MAX(after_id,?) WHERE id=1",(row["id"],))
            db.execute("UPDATE marketing_meta_preview_cursor_v2 SET after_id=MAX(after_id,?) WHERE id=1",(row["id"],))
        last = row["id"]
    return {"enabled":True,"processed":count,"story_replies":replies,"scanned":len(rows),"after_id":last,"has_more":batch["has_more"]}
