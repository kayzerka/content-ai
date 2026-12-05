"""Gateway-only normalization of verified archived Instagram events."""
from datetime import datetime, timezone
from urllib.parse import urlsplit

def _entry_timestamp(value):
    try:
        return _timestamp(float(value)*1000)
    except (ValueError,TypeError,OverflowError):
        return None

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
            if not comment or not media or not actor.isdigit() or actor==account:
                continue
            yield dict(platform="instagram",account_id=account,event_key="comment:"+comment,
                       external_post_id=media,event_type="comment",actor_id=actor or None,comment_text=value.get("text"),
                       comment_id=comment, username=(value.get("from") or {}).get("username"),
                       source_kind={"REELS":"reels_comment","STORY":"story_comment","FEED":"post_comment"}.get(str((value.get("media") or {}).get("media_product_type") or "").upper(), "comment_unknown"),
                       source_event_at=_entry_timestamp(entry.get("time")))

