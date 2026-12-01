"""Narrow read-only Instagram Business Discovery adapter; no generic Graph proxy."""
import os
import re
from datetime import datetime,timezone

GRAPH_BASE="https://graph.facebook.com/v25.0/"
USERNAME=re.compile(r"[A-Za-z0-9._]{1,30}")

class DiscoveryError(RuntimeError):
    def __init__(self,message,status=502):
        super().__init__(message)
        self.status=status

def count(value):
    return value if type(value) is int and value>=0 else None

def discover(username,limit=25,*,get=None):
    if not isinstance(username,str) or not USERNAME.fullmatch(username) or type(limit) is not int or not 1<=limit<=50:
        raise DiscoveryError("Invalid Instagram username or limit",422)
    token=(os.getenv("IG_DISCOVERY_ACCESS_TOKEN") or os.getenv("IG_ACCESS_TOKEN") or "").strip()
    account=os.getenv("IG_USER_ID","").strip()
    if not token or not re.fullmatch(r"[0-9]+",account):
        raise DiscoveryError("Instagram discovery credentials are not configured",503)
    import requests
    get=get or requests.get
    fields=(f"business_discovery.username({username})"
            "{username,followers_count,media_count,media.limit("+str(limit)+")"
            "{id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count}}")
    try:
        r=get(GRAPH_BASE+account,headers={"Authorization":"Bearer "+token},
              params={"fields":fields},timeout=(5,25),allow_redirects=False)
        payload=r.json()
    except Exception:
        raise DiscoveryError("Meta Graph API unavailable or invalid response") from None
    if not isinstance(payload,dict):
        raise DiscoveryError("Invalid Meta response")
    if not r.ok or "error" in payload:
        err=payload.get("error")
        err=err if isinstance(err,dict) else {}
        code=count(err.get("code"));subcode=count(err.get("error_subcode"))
        # Never forward Graph messages, URLs, credentials or paging URLs.
        raise DiscoveryError(f"Business Discovery rejected by Meta (HTTP {r.status_code}, code={code}, subcode={subcode})",
                             429 if r.status_code==429 else 502)
    profile=payload.get("business_discovery")
    if not isinstance(profile,dict):
        raise DiscoveryError("Meta did not return a discoverable professional account",404)
    from mobile_reference_links_v1 import normalize_url
    media=[]
    edge=profile.get("media") or {}
    for item in (edge.get("data") or [])[:limit]:
        if not isinstance(item,dict):continue
        try:url=normalize_url(item.get("permalink"))
        except (ValueError,TypeError):continue
        if not url.startswith("https://www.instagram.com/"):continue
        media.append({"id":str(item.get("id",""))[:80],"permalink":url,
                      "media_type":str(item.get("media_type",""))[:40],
                      "media_product_type":str(item.get("media_product_type",""))[:40],
                      "caption":str(item.get("caption") or "")[:2200],
                      "timestamp":str(item.get("timestamp") or "")[:40],
                      "likes":count(item.get("like_count")),"comments":count(item.get("comments_count"))})
    return {"source":"instagram_graph_v25_business_discovery","collected_at":datetime.now(timezone.utc).isoformat(),
            "username":username,"followers":count(profile.get("followers_count")),
            "media_count":count(profile.get("media_count")),"media":media,
            "has_more":bool((edge.get("paging") or {}).get("next")),
            "scope":"returned media sample only; views, reach, saves, sales and conversions are not available"}
