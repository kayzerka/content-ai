"""Read-only publication preflight; no network traffic and no outbound messages."""
import os
from urllib.parse import urlsplit

from fastapi import Depends
from marketing_campaign_core_v1 import read
from marketing_campaign_content_v1 import get
from marketing_studio_cards_v1 import schema as studio_schema
from marketing_campaign_schedule_v1 import schema as schedule_schema

TEXT_FORMATS = {"text", "post", "текст", "пост", "текстовий пост"}
IMAGE_FORMATS = {"image", "image_post", "photo", "фото", "зображення", "фотопост", "пост", "post"}


def inspect(db, cid):
    schedule_schema(db)
    studio_schema(db)
    campaign = read(db, cid)
    slots = db.execute("""SELECT * FROM marketing_publication_v1
        WHERE campaign_id=? AND status='SCHEDULED' ORDER BY scheduled_utc,id""",
                       (cid,)).fetchall()
    blockers = []
    available = {"instagram", "facebook", "telegram"}
    for slot in slots:
        p = dict(slot)
        item = p["content_id"]
        def block(reason):
            blockers.append({"publication_id": p["id"], "content_id": item, "code": reason})
        try:
            task = get(db, cid, item)
        except Exception:
            block("CONTENT_NOT_FOUND")
            continue
        if task["status"] != "APPROVED" or task["revision"] != p["content_revision"]:
            block("CONTENT_REVISION_NOT_APPROVED")
            continue
        fmt = str(task["brief"].get("format") or "").casefold().strip()
        if task["brief"].get("platform") != p["platform"]:
            block("PLAN_PLATFORM_MISMATCH")
            continue
        if not isinstance(task["text"], str) or not task["text"].strip():
            block("CONTENT_TEXT_MISSING")
            continue
        if p["platform"] not in available:
            block("PLATFORM_TRANSPORT_UNIMPLEMENTED")
        elif p["platform"] == "instagram":
            reel = fmt in {"reel", "reels", "рілс"}
            story = fmt in {"story", "stories", "сторіс"}
            if fmt not in IMAGE_FORMATS and not reel and not story:
                block("INSTAGRAM_FORMAT_UNSUPPORTED")
            if len(task["text"]) > 2200:
                block("INSTAGRAM_CAPTION_EXCEEDS_LIMIT")
            chosen = db.execute("""SELECT asset_id FROM marketing_selected_asset_v1
                   WHERE content_id=? AND revision=?""",
                                (item, p["content_revision"])).fetchone()
            assets = db.execute("""SELECT asset_id,url,kind FROM marketing_verified_asset_v1
                WHERE content_id=? AND revision=?""",
                                (item, p["content_revision"])).fetchall()
            valid = ([a for a in assets if a["asset_id"] == chosen[0]]
                     if chosen else list(assets))
            if len(valid) != 1:
                block("VERIFIED_IMAGE_SELECTION_REQUIRED")
                continue
            kind = valid[0]["kind"]
            if reel and kind != "video":
                block("INSTAGRAM_FORMAT_UNSUPPORTED")
                block("VERIFIED_VIDEO_REQUIRED")
                continue
            if not reel and not story and kind != "image":
                block("VERIFIED_IMAGE_SELECTION_REQUIRED")
                continue
            if kind not in ("image", "video"):
                block("INVALID_MEDIA_KIND")
                continue
            url = urlsplit(valid[0]["url"])
            try:
                url_port = url.port
            except ValueError:
                url_port = -1
            hosts = {v.strip().casefold() for v in
                     os.getenv("MARKETING_MEDIA_PUBLIC_HOSTS", "").split(",") if v.strip()}
            if (url.scheme != "https" or not url.hostname or
                url.hostname.casefold() not in hosts or url.username or url.password or
                url_port not in (None, 443)):
                block("VERIFIED_IMAGE_PUBLIC_HOST_NOT_ALLOWED")
            from marketing_studio_cards_v1 import public_base, load_file
            local = db.execute("SELECT 1 FROM marketing_studio_card_v1 WHERE asset_id=?",
                               (valid[0]["asset_id"],)).fetchone()
            if local:
                expected = (public_base() or "") + "/marketing-media/v1/" + valid[0]["asset_id"] + (
                    ".mp4" if kind=="video" else ".jpg")
                if valid[0]["url"] != expected or public_base() is None:
                    block("LOCAL_STUDIO_PUBLIC_HOST_DISABLED_OR_CHANGED")
                else:
                    try:
                        load_file(db, valid[0]["asset_id"], cid, item)
                    except Exception:
                        block("LOCAL_STUDIO_ASSET_INTEGRITY_FAILURE")
        elif p["platform"] == "facebook":
            if fmt not in TEXT_FORMATS:
                block("FACEBOOK_FORMAT_UNSUPPORTED")
        elif p["platform"] == "telegram":
            if fmt not in TEXT_FORMATS:
                block("TELEGRAM_FORMAT_UNSUPPORTED")
            if len(task["text"]) > 4096:
                block("TELEGRAM_TEXT_EXCEEDS_LIMIT")
    return {
        "campaign_id": cid,
        "scheduled_count": len(slots),
        "content_ready": bool(slots) and not blockers,
        "blockers": blockers,
        "publishing_enabled": os.getenv("MARKETING_WORKER_ENABLED", "0") == "1"
                              and os.getenv("MARKETING_PUBLICATION_LIVE_ENABLED", "0") == "1",
        "outbound": False,
    }


def register(router, auth, connect):
    @router.get("/marketing/v1/campaigns/{cid}/preflight",
                dependencies=[Depends(auth)])
    def preflight(cid: str):
        db = connect()
        try:
            return inspect(db, cid)
        finally:
            db.close()
