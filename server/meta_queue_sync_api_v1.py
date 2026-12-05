"""Authenticated API for Mac CRM synchronization."""

import hmac
import os
import uuid

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from meta_event_queue_v1 import acknowledge, claim_batch

router = APIRouter(prefix="/api/meta-queue")


def authorize(authorization: str | None):
    expected = os.getenv("META_QUEUE_SYNC_TOKEN", "").strip()

    if not expected:
        raise HTTPException(503, "Queue sync not configured")

    if not authorization or not hmac.compare_digest(
        authorization,
        "Bearer " + expected,
    ):
        raise HTTPException(401, "Unauthorized")


class AckRequest(BaseModel):
    event_id: int = Field(gt=0)
    lease_id: uuid.UUID


@router.post("/claim")
def claim(
    authorization: str | None = Header(default=None),
):
    authorize(authorization)

    try:
        return claim_batch(limit=25, lease_seconds=600)
    except Exception:
        raise HTTPException(503, "Queue unavailable")


@router.post("/ack")
def ack(
    request: AckRequest,
    authorization: str | None = Header(default=None),
):
    authorize(authorization)

    try:
        acknowledged = acknowledge(
            request.event_id,
            str(request.lease_id),
        )
    except Exception:
        raise HTTPException(503, "Queue unavailable")

    if not acknowledged:
        raise HTTPException(409, "Lease expired or event already processed")

    return {"ok": True, "acknowledged": True}


@router.get("/history")
def history(
    after_id: int = 0,
    limit: int = 100,
    authorization: str | None = Header(default=None),
):
    """Authenticated read-only Meta event history."""
    authorize(authorization)

    if after_id < 0 or not 1 <= limit <= 100:
        raise HTTPException(422, "Invalid pagination")

    try:
        from meta_event_queue_v1 import history_batch
        return history_batch(after_id=after_id, limit=limit)
    except Exception:
        raise HTTPException(503, "Queue history unavailable")


@router.get("/instagram-history-check")
def instagram_history_check(
    authorization: str | None = Header(default=None),
):
    """Read-only Instagram Graph API access check on Render."""
    authorize(authorization)

    import requests

    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    page_id = os.getenv("FB_PAGE_ID", "").strip()
    ig_id = os.getenv("IG_USER_ID", "").strip()

    configured = {
        "FB_PAGE_ACCESS_TOKEN": bool(token),
        "FB_PAGE_ID": bool(page_id),
        "IG_USER_ID": bool(ig_id),
    }

    if not all(configured.values()):
        return {
            "ok": False,
            "reason": "MISSING_CONFIGURATION",
            "configured": configured,
        }

    try:
        response = requests.get(
            f"https://graph.facebook.com/v25.0/{page_id}/conversations",
            params={
                "platform": "instagram",
                "fields": "id,updated_time",
                "limit": 5,
                "access_token": token,
            },
            timeout=20,
        )
        result = response.json()

        if not response.ok or "error" in result:
            error = result.get("error") or {}
            return {
                "ok": False,
                "reason": "META_API_ERROR",
                "code": error.get("code"),
                "subcode": error.get("error_subcode"),
                "error_type": error.get("type"),
            }

        return {
            "ok": True,
            "conversations_in_first_page": len(result.get("data", [])),
            "has_more": bool(
                (result.get("paging") or {}).get("next")
            ),
            "crm_writes": False,
            "outbound_messages": False,
        }

    except Exception as exc:
        return {
            "ok": False,
            "reason": "META_REQUEST_FAILED",
            "error_type": type(exc).__name__,
        }

@router.get("/instagram-history-page")
def instagram_history_page(
    kind: str = "conversations",
    conversation_id: str = "",
    after: str = "",
    include_story: bool = False,
    authorization: str | None = Header(default=None),
):
    """Authenticated, read-only Instagram Direct pagination."""
    authorize(authorization)

    import re
    import requests

    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    page_id = os.getenv("FB_PAGE_ID", "").strip()

    if not token or not page_id:
        raise HTTPException(503, "Meta credentials unavailable")

    if kind == "conversations":
        path = page_id + "/conversations"
        params = {
            "platform": "instagram",
            "fields": "id,updated_time,participants",
            "limit": 25,
        }
    elif kind == "messages":
        if not re.fullmatch(r"[A-Za-z0-9_]+", conversation_id):
            raise HTTPException(422, "Invalid conversation ID")
        path = conversation_id + "/messages"
        params = {
            "fields": "id,message,from,to,created_time" + (",story" if include_story else ""),
            "limit": 25,
        }
    else:
        raise HTTPException(422, "Invalid kind")

    if after:
        if len(after) > 2048 or any(c.isspace() for c in after):
            raise HTTPException(422, "Invalid cursor")
        params["after"] = after

    try:
        response = requests.get(
            "https://graph.facebook.com/v25.0/" + path,
            params={**params, "access_token": token},
            timeout=30,
        )
        result = response.json()
    except (requests.RequestException, ValueError):
        raise HTTPException(502, "Meta request failed")

    if not response.ok or "error" in result:
        error = result.get("error") or {}
        return {
            "ok": False,
            "code": error.get("code"),
            "subcode": error.get("error_subcode"),
        }

    paging = result.get("paging") or {}
    cursors = paging.get("cursors") or {}

    return {
        "ok": True,
        "data": result.get("data") or [],
        "account_id": os.getenv("IG_USER_ID", "").strip(),
        "page_id": page_id,
        "has_more": bool(paging.get("next")),
        "next_after": cursors.get("after") or "",
    }


class DiscoveryRequest(BaseModel):
    username: str = Field(min_length=1,max_length=30,pattern=r"^[A-Za-z0-9._]+$")
    limit: int = Field(default=25,ge=1,le=50)


@router.post("/business-discovery")
def business_discovery(request: DiscoveryRequest, authorization: str | None = Header(default=None)):
    """Read-only bridge: existing Mac sync credential; Meta credential stays here."""
    authorize(authorization)
    from marketing_business_discovery_v1 import discover, DiscoveryError
    try:
        return discover(request.username,request.limit)
    except DiscoveryError as exc:
        raise HTTPException(exc.status,str(exc)) from None

@router.get("/instagram-stories")
def instagram_stories(authorization: str | None = Header(default=None)):
    """Read-only active Stories through Render. Meta credentials never leave Render."""
    authorize(authorization)
    import requests
    import logging
    from datetime import datetime, timezone
    logger = logging.getLogger("uvicorn.error")

    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    account = os.getenv("IG_USER_ID", "").strip()
    if not token or not account.isdigit():
        return {"ok": False, "reason": "MISSING_CONFIGURATION"}

    params = {"fields": "id,media_type,timestamp,media_url,thumbnail_url,permalink,caption", "limit": 100}
    rows = []
    seen = set()
    minimal = False
    for _ in range(10):
        try:
            response = requests.get(
                f"https://graph.facebook.com/v25.0/{account}/stories",
                params=params,
                headers={"Authorization": "Bearer " + token},
                timeout=20,
            )
            result = response.json()
        except (requests.RequestException, ValueError):
            logger.warning("META_STORIES_RESULT reason=META_REQUEST_FAILED")
            return {"ok": False, "reason": "META_REQUEST_FAILED"}
        if not response.ok or not isinstance(result, dict) or "error" in result:
            error = result.get("error", {}) if isinstance(result, dict) else {}
            # Optional metadata can be unsupported on a Story edge. Keep the
            # same account and credentials; retry only the initial read with core fields.
            if error.get("code") == 100 and not minimal and not rows and not params.get("after"):
                minimal = True
                params["fields"] = "id,media_type,timestamp,media_url"
                logger.info("META_STORIES_FIELDS_FALLBACK code=100")
                continue
            logger.warning("META_STORIES_RESULT reason=META_API_ERROR code=%s subcode=%s",
                           error.get("code"), error.get("error_subcode"))
            return {"ok": False, "reason": "META_API_ERROR", "code": error.get("code"),
                    "subcode": error.get("error_subcode")}
        items = result.get("data")
        if not isinstance(items, list):
            return {"ok": False, "reason": "INVALID_META_RESPONSE"}
        for item in items:
            if not isinstance(item, dict):
                continue
            media_id = str(item.get("id", ""))
            if not media_id.isdigit() or media_id in seen:
                continue
            seen.add(media_id)
            rows.append({key: item.get(key) for key in ("id", "media_type", "timestamp", "media_url", "thumbnail_url", "permalink", "caption")})
        paging = result.get("paging") or {}
        if not paging.get("next"):
            missing = 0
            dates = {}
            for row in rows:
                try:
                    value = datetime.fromisoformat(str(row.get("timestamp") or "").replace("Z","+00:00"))
                    if value.tzinfo is None:
                        raise ValueError("timezone missing")
                    day = value.astimezone(timezone.utc).date().isoformat()
                    dates[day] = dates.get(day, 0) + 1
                except (ValueError,TypeError,OverflowError):
                    missing += 1
            logger.info("META_STORIES_RESULT active=%s undated=%s dates_utc=%s minimal_fields=%s",
                        len(rows), missing, dates, minimal)
            return {"ok": True, "account_id": account, "data": rows,
                    "active_count": len(rows), "undated_count": missing}
        after = (paging.get("cursors") or {}).get("after")
        if not isinstance(after, str) or not after or after == params.get("after"):
            return {"ok": False, "reason": "INVALID_META_CURSOR"}
        params["after"] = after
    return {"ok": False, "reason": "STORIES_PAGINATION_LIMIT"}


@router.get("/instagram-story-detail")
def instagram_story_detail(
    media_id: str,
    message_id: str = "",
    authorization: str | None = Header(default=None),
):
    """Resolve an owned Story or an inbound reply to that exact Story, never a guessed permalink."""
    authorize(authorization)
    import re
    import requests

    if not re.fullmatch(r"[0-9]{1,100}", media_id):
        raise HTTPException(422, "Invalid Story ID")
    if message_id and not re.fullmatch(r"[A-Za-z0-9_:.=+-]{1,512}", message_id):
        raise HTTPException(422, "Invalid message ID")
    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    account = os.getenv("IG_USER_ID", "").strip()
    page = os.getenv("FB_PAGE_ID", "").strip()
    if not token or not account.isdigit():
        return {"ok": False, "reason": "MISSING_CONFIGURATION"}

    def fetch(ident, fields):
        try:
            response = requests.get("https://graph.facebook.com/v25.0/" + ident,
                params={"fields": fields}, headers={"Authorization": "Bearer " + token},
                timeout=12)
            body = response.json()
            if response.ok and isinstance(body, dict) and "error" not in body:
                return body, None
            error = body.get("error", {}) if isinstance(body, dict) else {}
            return None, {"code": error.get("code"), "subcode": error.get("error_subcode")}
        except (requests.RequestException, ValueError):
            return None, {"reason": "META_REQUEST_FAILED"}

    media, error = fetch(media_id, "id,owner,media_product_type,media_type,media_url,thumbnail_url,permalink,timestamp,caption")
    if (media and str(media.get("id")) == media_id
        and str((media.get("owner") or {}).get("id")) == account
        and media.get("media_product_type") == "STORY"):
        return {"ok": True, "account_id": account, "media_id": media_id,
                "source": "owned_story", **{k: media.get(k) for k in
                ("media_type", "media_url", "thumbnail_url", "permalink", "timestamp", "caption")}}
    if message_id:
        message, message_error = fetch(message_id, "id,from,to,story")
        if message and str(message.get("id")) == message_id:
            recipients = (message.get("to") or {}).get("data") or []
            sender = str((message.get("from") or {}).get("id") or "")
            owned = {account, page} - {""}
            stories = message.get("story") or []
            if isinstance(stories, dict):
                stories = stories.get("data") or [stories]
            if sender and sender not in owned and any(str(x.get("id")) in owned for x in recipients if isinstance(x,dict)):
                for story in stories:
                    if isinstance(story,dict) and str(story.get("id")) == media_id and isinstance(story.get("link"),str):
                        return {"ok": True, "account_id": account, "media_id": media_id,
                                "source": "verified_reply", "media_url": story["link"],
                                "permalink": story["link"]}
    return {"ok": False, "reason": "STORY_MEDIA_UNAVAILABLE", "meta_error": error}


@router.get("/instagram-media")
def instagram_media(after: str = "", authorization: str | None = Header(default=None)):
    """Read one page of owned feed/Reels media. No publishing or messaging."""
    authorize(authorization)
    import requests
    import logging
    account = os.getenv("IG_USER_ID", "").strip()
    token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    if not account.isdigit() or not token:
        return {"ok": False, "reason": "MISSING_CONFIGURATION"}
    if len(after) > 2048:
        raise HTTPException(422, "Invalid cursor")
    params = {"fields":"id,media_type,media_product_type,timestamp,caption,permalink,media_url,thumbnail_url,comments_count","limit":100}
    if after:
        params["after"] = after
    try:
        for attempt in range(2):
            response = requests.get(f"https://graph.facebook.com/v25.0/{account}/media",
                params=params,headers={"Authorization":"Bearer "+token},timeout=20)
            data = response.json()
            if response.ok and isinstance(data,dict) and "error" not in data:
                break
            err = data.get("error",{}) if isinstance(data,dict) else {}
            if attempt == 0 and err.get("code") == 100:
                params["fields"] = "id,media_type,media_product_type,timestamp,caption,permalink"
                continue
            logging.getLogger("uvicorn.error").warning("META_MEDIA_RESULT code=%s subcode=%s",err.get("code"),err.get("error_subcode"))
            return {"ok":False,"reason":"META_API_ERROR","code":err.get("code"),"subcode":err.get("error_subcode")}
    except (requests.RequestException,ValueError):
        return {"ok":False,"reason":"META_REQUEST_FAILED"}
    if not isinstance(data.get("data"),list):
        return {"ok":False,"reason":"INVALID_META_RESPONSE"}
    rows = []
    seen = set()
    skipped_types = {}
    for item in data["data"]:
        if not isinstance(item,dict):
            continue
        ident = str(item.get("id") or "")
        if not ident.isdigit() or ident in seen:
            continue
        kind = item.get("media_product_type")
        if kind not in ("FEED","REELS"):
            # Missing product type must not discard confirmed images/carousels
            # returned by the account's own /media edge (not /stories).
            if not kind and item.get("media_type") in ("IMAGE","CAROUSEL_ALBUM"):
                item = dict(item, media_product_type="FEED")
            else:
                key = str(kind or "MISSING")[:32]
                skipped_types[key] = skipped_types.get(key,0)+1
                continue
        seen.add(ident)
        rows.append({k:item.get(k) for k in ("id","media_type","media_product_type","timestamp","caption","permalink","media_url","thumbnail_url","comments_count")})
    paging = data.get("paging") or {}
    more = bool(paging.get("next"))
    cursor = (paging.get("cursors") or {}).get("after") if more else None
    if more and (not isinstance(cursor,str) or not cursor or cursor == after):
        return {"ok":False,"reason":"INVALID_META_CURSOR"}
    from datetime import datetime
    from zoneinfo import ZoneInfo
    counts = {}
    for row in rows:
        try:
            stamp = datetime.fromisoformat(str(row.get("timestamp") or "").replace("Z","+00:00"))
            day = stamp.astimezone(ZoneInfo("Europe/Berlin")).date().isoformat() if stamp.tzinfo else "undated"
        except (ValueError,TypeError,OverflowError):
            day = "undated"
        key = day + ":" + row["media_product_type"]
        counts[key] = counts.get(key,0)+1
    logging.getLogger("uvicorn.error").info("META_MEDIA_RESULT received=%s accepted=%s by_day=%s skipped_types=%s has_more=%s",
        len(data["data"]),len(rows),counts,skipped_types,more)
    return {"ok":True,"account_id":account,"data":rows,"has_more":more,"next_after":cursor}
