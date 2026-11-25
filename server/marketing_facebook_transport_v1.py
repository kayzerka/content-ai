"""Facebook Page editorial text transport, disabled by default."""
import os
import re
import requests

def config():
    if os.getenv("MARKETING_FACEBOOK_ENABLED","0")!="1":
        return None
    page=os.getenv("FB_PAGE_ID","").strip()
    token=(os.getenv("FB_PAGE_TOKEN_V2","").strip() or os.getenv("FB_PAGE_ACCESS_TOKEN","").strip())
    version=os.getenv("META_GRAPH_VERSION","v19.0").strip()
    if not re.fullmatch(r"[0-9]+",page) or not token or not re.fullmatch(r"v[0-9]+\\.[0-9]+",version):
        return None
    return page,token,version

def publish(job,item):
    if os.getenv("MARKETING_PUBLICATION_LIVE_ENABLED","0")!="1":
        raise ValueError("live_disabled")
    cfg=config()
    if not cfg or job["platform"]!="facebook":
        raise ValueError("facebook_not_configured")
    if item["brief"]["format"].strip().lower() not in ("text","post","текст","пост","текстовий пост"):
        raise ValueError("unsupported_facebook_format")
    text=item.get("text")
    if not isinstance(text,str) or not text.strip():
        raise ValueError("empty_facebook_text")
    page,token,version=cfg
    response=requests.post(f"https://graph.facebook.com/{version}/{page}/feed",
        data={"message":text,"access_token":token},timeout=30)
    data=response.json()
    external_id=data.get("id")
    if not response.ok or "error" in data or not isinstance(external_id,str) or not external_id.startswith(page+"_"):
        raise ValueError("facebook_confirmation_missing")
    return external_id

def transports():
    return {"facebook":publish} if config() else {}
