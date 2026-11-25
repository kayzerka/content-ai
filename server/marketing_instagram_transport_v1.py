"""Instagram image transport. Requires a trusted, revision-bound asset resolver."""
import os
import re
import time
from urllib.parse import urlsplit
import requests

def config():
    if os.getenv("MARKETING_INSTAGRAM_ENABLED","0")!="1":
        return None
    account=os.getenv("IG_USER_ID","").strip()
    token=os.getenv("IG_ACCESS_TOKEN","").strip()
    hosts={h.strip().lower() for h in os.getenv("MARKETING_MEDIA_PUBLIC_HOSTS","").split(",") if h.strip()}
    return (account,token,hosts) if re.fullmatch(r"[0-9]+",account) and token and hosts else None

def transport(resolve_verified_asset):
    if not callable(resolve_verified_asset):
        raise TypeError("trusted_asset_resolver_required")
    def publish(job,item):
        cfg=config()
        if os.getenv("MARKETING_PUBLICATION_LIVE_ENABLED","0")!="1" or not cfg or job["platform"]!="instagram":
            raise ValueError("instagram_disabled")
        account,token,hosts=cfg
        asset=resolve_verified_asset(job["content_id"],job["content_revision"])
        if not asset or asset.get("kind")!="image" or asset.get("verified") is not True or asset.get("content_id")!=job["content_id"] or asset.get("revision")!=job["content_revision"]:
            raise ValueError("verified_image_required")
        url=asset["url"]
        parsed=urlsplit(url)
        if parsed.scheme!="https" or parsed.hostname not in hosts or parsed.username or parsed.password or parsed.port not in (None,443):
            raise ValueError("media_host_not_allowed")
        caption=item.get("text")
        if not isinstance(caption,str) or not caption.strip() or len(caption)>2200:
            raise ValueError("invalid_caption")
        base="https://graph.facebook.com/v25.0/"
        def request(method,path,**kwargs):
            r=requests.request(method,base+path,headers={"Authorization":"Bearer "+token},timeout=30,**kwargs)
            data=r.json()
            if not r.ok or "error" in data:
                raise ValueError("instagram_graph_error")
            return data
        container=request("POST",account+"/media",data={"image_url":url,"caption":caption}).get("id")
        if not isinstance(container,str) or not container.isdigit():
            raise ValueError("container_id_missing")
        for _ in range(20):
            state=request("GET",container,params={"fields":"status_code"}).get("status_code")
            if state=="FINISHED":
                break
            if state in ("ERROR","EXPIRED","PUBLISHED"):
                raise ValueError("container_not_publishable")
            time.sleep(5)
        else:
            raise ValueError("container_readiness_timeout")
        external=request("POST",account+"/media_publish",data={"creation_id":container}).get("id")
        if not isinstance(external,str) or not external.isdigit():
            raise ValueError("publication_confirmation_missing")
        return external
    return publish

def transports(resolve_verified_asset=None):
    return {"instagram":transport(resolve_verified_asset)} if config() and callable(resolve_verified_asset) else {}
