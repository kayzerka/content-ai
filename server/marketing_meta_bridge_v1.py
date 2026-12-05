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
            if recipient!=account or not sender or sender==account or not mid or message.get("is_echo"):
                continue
            yield dict(platform="instagram",account_id=account,event_key="message:"+mid,
                       external_post_id=media or "direct:"+account,event_type="message",actor_id=sender,
                       source_kind="story_reply" if media else "direct",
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
                       external_post_id=media,event_type="comment",actor_id=actor or None,comment_text=value.get("text"),
                       comment_id=comment, username=(value.get("from") or {}).get("username"),
                       source_kind={"REELS":"reels_comment","STORY":"story_comment","FEED":"post_comment"}.get(str((value.get("media") or {}).get("media_product_type") or "").upper(), "comment_unknown"),
                       source_event_at=_timestamp(float(entry["time"])*1000) if entry.get("time") else None)

def confirm_archive_direct(db,payload,accounts):
    from marketing_funnel_bridge_v1 import confirm_manual_direct
    if payload.get("object")!="instagram":
        return 0
    count=0
    for entry in payload.get("entry",[]):
        account=str(entry.get("id") or "")
        if account not in accounts:
            continue
        for event in entry.get("messaging",[]):
            msg=event.get("message") or {}
            actor=str((event.get("sender") or {}).get("id") or "")
            if actor==account or str((event.get("recipient") or {}).get("id") or "")!=account or msg.get("is_echo") or msg.get("reply_to"):
                continue
            count+=int(confirm_manual_direct(db,account,actor,str(msg.get("mid") or ""),_timestamp(event.get("timestamp")),msg.get("text")))
    return count


def referral_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_story_referral_v1 (
        account_id TEXT NOT NULL, ref TEXT NOT NULL, media_id TEXT NOT NULL,
        expires_utc TEXT NOT NULL, PRIMARY KEY(account_id,ref), UNIQUE(account_id,media_id))""")


def referral_events(db,payload,allowed_accounts):
    """Recognize only signed, explicitly mapped ig.me referrals, not generic sticker clicks."""
    import hashlib
    import json
    if payload.get("object")!="instagram":
        return
    referral_schema(db)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='marketing_imported_story_v1'").fetchone():
        return
    for entry in payload.get("entry",[]):
        account=str(entry.get("id") or "")
        if account not in allowed_accounts:
            continue
        events=list(entry.get("messaging") or [])
        events.extend(c.get("value") or {} for c in entry.get("changes",[])
                      if c.get("field")=="messaging_referral")
        for event in events:
            message=event.get("message") or {}
            referral=event.get("referral") or message.get("referral") or (event.get("postback") or {}).get("referral") or {}
            sender=str((event.get("sender") or {}).get("id") or "")
            recipient=str((event.get("recipient") or {}).get("id") or "")
            ref=referral.get("ref")
            if (recipient!=account or not sender.isdigit() or sender==account or message.get("is_echo")
                or referral.get("source")!="SHORTLINK" or referral.get("type")!="OPEN_THREAD"
                or not isinstance(ref,str) or not ref or len(ref)>100):
                continue
            row=db.execute("""SELECT r.media_id,r.expires_utc,p.scheduled_utc,c.brief_json
                FROM marketing_story_referral_v1 r
                JOIN marketing_imported_story_v1 i ON i.account_id=r.account_id AND i.media_id=r.media_id
                JOIN marketing_publication_v1 p ON p.id=i.publication_id
                JOIN marketing_content_v1 c ON c.id=p.content_id
                WHERE r.account_id=? AND r.ref=? AND p.status='PUBLISHED'""",(account,ref)).fetchone()
            if not row or json.loads(row[3]).get("campaign_day") not in (1,2,3):
                continue
            stamp=_timestamp(event.get("timestamp"))
            if not stamp:
                continue
            received=datetime.fromisoformat(stamp)
            published=datetime.fromisoformat(row[2].replace("Z","+00:00"))
            expires=datetime.fromisoformat(row[1])
            if not published<=received<expires or received>datetime.now(timezone.utc):
                continue
            # One entry per person and mapped referral, even after repeated taps.
            key=hashlib.sha256(json.dumps([account,ref,sender],separators=(",",":")).encode()).hexdigest()
            yield dict(platform="instagram",account_id=account,event_key="referral:"+key,
                external_post_id=row[0],event_type="referral",actor_id=sender,
                comment_text=ref,source_event_at=stamp)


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
    referral_schema(db)
    db.execute("CREATE TABLE IF NOT EXISTS marketing_meta_referral_cursor_v3 (id INTEGER PRIMARY KEY CHECK(id=1), after_id INTEGER NOT NULL)")
    db.execute("INSERT OR IGNORE INTO marketing_meta_referral_cursor_v3 VALUES(1,0)")
    db.commit()
    cursor=db.execute("SELECT after_id FROM marketing_meta_referral_cursor_v3 WHERE id=1").fetchone()[0]
    batch=history_batch(after_id=cursor,limit=limit)
    rows = batch.get("events")
    if not isinstance(rows, list) or type(batch.get("has_more")) is not bool:
        raise HTTPException(502,"Render archive response invalid")
    last = cursor
    count = 0
    replies = referrals = 0
    from itertools import chain
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= last or not isinstance(row.get("payload"),dict):
            raise HTTPException(502,"Render archive cursor or event invalid")
        for event in chain(normalize(row["payload"],accounts),referral_events(db,row["payload"],accounts)):
            stamp = event.pop("source_event_at", None)
            url = event.pop("source_story_url", None)
            permalink = event.pop("source_story_permalink", None)
            saved = ingest_verified(db,**event)
            if stamp or url or permalink:
                with db:
                    db.execute("UPDATE marketing_event_v1 SET source_event_at=COALESCE(source_event_at,?),source_story_url=COALESCE(?,source_story_url),source_story_permalink=COALESCE(?,source_story_permalink) WHERE id=?",(stamp,url,permalink,saved["id"]))
            count += 1
            replies += int(event["event_type"] == "message")
            referrals += int(event["event_type"] == "referral")
        from crm_instagram_triggers_v1 import ingest_payload
        ingest_payload(db,row["payload"],row["id"])
        confirm_archive_direct(db,row["payload"],accounts)
        with db:
            db.execute("UPDATE marketing_meta_cursor_v1 SET after_id=MAX(after_id,?) WHERE id=1",(row["id"],))
            db.execute("UPDATE marketing_meta_preview_cursor_v2 SET after_id=MAX(after_id,?) WHERE id=1",(row["id"],))
            db.execute("UPDATE marketing_meta_referral_cursor_v3 SET after_id=MAX(after_id,?) WHERE id=1",(row["id"],))
        last = row["id"]
    return {"enabled":True,"processed":count,"story_replies":replies,"referrals":referrals,"scanned":len(rows),"after_id":last,"has_more":batch["has_more"]}

def direct_story_events(payload, account, published):
    """Only import explicit story references for this account's confirmed publications."""
    import re
    if str(payload.get("account_id") or "") != account:
        raise HTTPException(502,"Render Direct account mismatch")
    owned={account,str(payload.get("page_id") or "")}-{""}
    for msg in payload.get("data", []):
        if not isinstance(msg,dict):
            continue
        sender=str((msg.get("from") or {}).get("id") or "")
        recipients=(msg.get("to") or {}).get("data") or []
        mid=str(msg.get("id") or "")
        if (not sender.isdigit() or sender in owned or not mid
            or not any(str(x.get("id")) in owned for x in recipients if isinstance(x,dict))):
            continue
        try:
            stamp=datetime.fromisoformat(str(msg.get("created_time")).replace("Z","+00:00"))
            if stamp.tzinfo is None:
                continue
        except (ValueError,TypeError):
            continue
        refs=msg.get("story") or []
        if isinstance(refs,dict):
            refs=refs.get("data") or [refs]
        if not isinstance(refs,list):
            continue
        # A mention or a reply to somebody else's story is excluded by exact owned media ID.
        matches={str(ref.get("id")):ref for ref in refs if isinstance(ref,dict)
                 and str(ref.get("id")) in published}
        if len(matches)!=1:
            continue
        media,ref=next(iter(matches.items()))
        if stamp < published[media]:
            continue
        yield dict(platform="instagram",account_id=account,event_key="message:"+mid,
            external_post_id=media,event_type="message",actor_id=sender,
            comment_text=msg.get("message"),source_event_at=stamp.astimezone(timezone.utc).isoformat(),
            source_story_url=safe_story_url(ref.get("link")),source_story_permalink=safe_story_permalink(ref.get("link")))


def recover_direct_page(db,cid,after="",offset=0):
    """Read one bounded slice of conversations via Render; no sends or inferred matches."""
    import re
    from marketing_campaign_events_v1 import reconcile_unmatched
    from marketing_funnel_bridge_v1 import enroll_interest
    from marketing_story_import_v1 import import_schema, account_config
    from marketing_campaign_core_v1 import read
    import stories_sales_method_v1 as stories
    import_schema(db)
    if read(db,cid)["draft"].get("sales_algorithm")!=stories.KEY:
        raise HTTPException(422,"stories_method_required")
    account=account_config()
    published={}
    for row in db.execute("""SELECT i.media_id,p.scheduled_utc
        FROM marketing_imported_story_v1 i JOIN marketing_publication_v1 p ON p.id=i.publication_id
        WHERE p.campaign_id=? AND p.status='PUBLISHED' AND i.account_id=?""",(cid,account)):
        stamp=datetime.fromisoformat(row[1].replace("Z","+00:00"))
        if stamp.tzinfo:
            published[row[0]]=stamp
    db.commit()
    if not published:
        raise HTTPException(409,"Немає прив’язаної Stories.")
    def page(params):
        data=gateway_get("/api/meta-queue/instagram-history-page",params)
        if not data.get("ok"):
            raise HTTPException(502,"Render Direct: "+str(data.get("code") or data.get("reason") or "META_ERROR"))
        if str(data.get("account_id") or "")!=account:
            raise HTTPException(502,"Render Direct account mismatch")
        if not isinstance(data.get("data"),list):
            raise HTTPException(502,"Render Direct response invalid")
        return data
    conv=page({"kind":"conversations","after":after})
    rows=conv["data"]
    if offset>len(rows):
        raise HTTPException(409,"Direct page changed; restart synchronization")
    scanned=matched=0
    for conversation in rows[offset:offset+3]:
        ident=str(conversation.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_]+",ident):
            raise HTTPException(502,"Invalid Render conversation ID")
        # Meta exposes details for only the most recent messages.
        messages=page({"kind":"messages","conversation_id":ident,"include_story":"true"})
        scanned+=len(messages["data"])
        from marketing_funnel_bridge_v1 import confirm_manual_direct
        owned={account,str(messages.get("page_id") or "")}-{ "" }
        for msg in messages["data"]:
            if not isinstance(msg,dict) or msg.get("story"):
                continue
            actor=str((msg.get("from") or {}).get("id") or "")
            recipients=(msg.get("to") or {}).get("data") or []
            if actor in owned or not any(str(r.get("id")) in owned for r in recipients if isinstance(r,dict)):
                continue
            matched+=int(confirm_manual_direct(db,account,actor,str(msg.get("id") or ""),msg.get("created_time"),msg.get("message")))
        for event in direct_story_events(messages,account,published):
            stamp=event.pop("source_event_at")
            url=event.pop("source_story_url")
            permalink=event.pop("source_story_permalink")
            saved=ingest_verified(db,**event)
            with db:
                db.execute("""UPDATE marketing_event_v1 SET
                    source_event_at=COALESCE(source_event_at,?),
                    source_story_url=COALESCE(?,source_story_url),
                    source_story_permalink=COALESCE(?,source_story_permalink)
                    WHERE id=?""",(stamp,url,permalink,saved["id"]))
            matched+=1
    end=min(offset+3,len(rows))
    more=end<len(rows) or bool(conv.get("has_more"))
    next_after=after if end<len(rows) else (conv.get("next_after") or "")
    next_offset=end if end<len(rows) else 0
    if more and (next_after,next_offset)==(after,offset):
        raise HTTPException(502,"Render Direct cursor did not advance")
    reconciled=reconcile_unmatched(db)
    result=enroll_interest(db,cid)
    return dict(result,scanned=scanned,matched=matched,reconciled=reconciled,
                has_more=more,next_after=next_after,next_offset=next_offset,outbound=False)
