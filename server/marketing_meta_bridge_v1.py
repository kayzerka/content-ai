"""Independent replay cursor over the existing signed Meta archive.
Only explicit Instagram comment IDs and media IDs are accepted.
No messaging or CRM enrollment is performed here.
"""
import os
import hashlib
import json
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
                       comment_text=message.get("text"))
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

def replay(db, limit=100):
    if os.getenv("MARKETING_META_BRIDGE_ENABLED","0")!="1":
        return {"enabled":False,"processed":0}
    accounts={s.strip() for s in os.getenv("MARKETING_META_ACCOUNT_IDS","").split(",") if s.strip()}
    if not accounts:
        raise RuntimeError("marketing_meta_account_allowlist_missing")
    from meta_event_queue_v1 import history_batch
    schema(db)
    db.execute("CREATE TABLE IF NOT EXISTS marketing_meta_cursor_v1 (id INTEGER PRIMARY KEY CHECK(id=1), after_id INTEGER NOT NULL)")
    db.execute("INSERT OR IGNORE INTO marketing_meta_cursor_v1 VALUES(1,0)")
    db.commit()
    cursor=db.execute("SELECT after_id FROM marketing_meta_cursor_v1 WHERE id=1").fetchone()[0]
    batch=history_batch(after_id=cursor,limit=limit)
    count=0
    for row in batch["events"]:
        for event in normalize(row["payload"],accounts):
            ingest_verified(db,**event)
            count+=1
        with db:
            db.execute("UPDATE marketing_meta_cursor_v1 SET after_id=MAX(after_id,?) WHERE id=1",(row["id"],))
    return {"enabled":True,"processed":count,"has_more":batch["has_more"]}
