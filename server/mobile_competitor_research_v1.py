"""Mac-only competitor research: official metadata, bounded local reference downloads.
No media, ASR, model or library work runs on Render.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv

HERE=Path(__file__).resolve().parent
SEEDS={"sales":["klimova_gambit","dariyakolomys","anika_kulikovska","gaarmash_"],
       "niche":["darina_savenok","viktoria_tarangul","michaelroach.dwi"]}
# Candidate handles only; API determines whether a profile is available.
def bridge(username,limit):
    import requests
    from marketing_business_discovery_v1 import USERNAME,DiscoveryError
    base=os.getenv("META_QUEUE_BASE_URL","").strip().rstrip("/")
    token=os.getenv("META_QUEUE_SYNC_TOKEN","").strip()
    p=urlsplit(base)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ("","/") or not token:
        raise DiscoveryError("Configure existing META_QUEUE_BASE_URL and META_QUEUE_SYNC_TOKEN on Mac",503)
    if not USERNAME.fullmatch(username):raise ValueError("Invalid username")
    try:
        r=requests.post(base+"/api/meta-queue/business-discovery",headers={"Authorization":"Bearer "+token},
                        json={"username":username,"limit":limit},timeout=(5,40),allow_redirects=False)
        data=r.json()
    except Exception:
        raise DiscoveryError("Render discovery bridge unavailable") from None
    if not r.ok:
        detail=data.get("detail") if isinstance(data,dict) else None
        safe=detail if isinstance(detail,str) and re.fullmatch(r"[A-Za-z0-9 (),=._:-]{1,180}",detail) else "Request rejected"
        raise DiscoveryError(f"Render HTTP {r.status_code}: {safe}",r.status_code)
    if not isinstance(data,dict) or data.get("source")!="instagram_graph_v25_business_discovery":
        raise DiscoveryError("Unexpected bridge response")
    return data

def ranked(profile,top=2):
    # Rank within each account, not across creators with different audiences.
    # No invented views and no missing counts coerced to zero.
    rows=[]
    for row in profile.get("media",[]):
        if row.get("media_type")!="VIDEO" and row.get("media_product_type")!="REELS":continue
        l,c=row.get("likes"),row.get("comments")
        if type(l) is not int or type(c) is not int or min(l,c)<0:continue
        rows.append(dict(row,public_interactions=l+c))
    return sorted(rows,key=lambda x:(x["public_interactions"],x["timestamp"]),reverse=True)[:top]

def save_json(path,value):
    from mobile_earshot_v1 import write_json
    path.parent.mkdir(parents=True,exist_ok=True)
    write_json(path,value)

def download_rows(root,group,username,rows):
    from mobile_reference_links_v1 import download_reference,normalize_url
    inbox=root/"reference-inbox"/"common"
    inbox.mkdir(parents=True,exist_ok=True)
    output=[]
    for row in rows:
        url=normalize_url(row["permalink"])
        short=url.rstrip("/").rsplit("/",1)[-1]
        key=hashlib.sha256(url.encode()).hexdigest()[:12]
        existing=[p for p in inbox.glob("*") if p.is_file() and p.suffix.lower() in (".mp4",".mov",".webm",".mkv",".m4v") and (p.stem==short or p.stem==key)]
        if existing:
            output.append(dict(row,file=existing[0].name,download_status="existing"));continue
        if sum(1 for p in (root/"reference-inbox").rglob("*") if p.is_file() and p.suffix.lower() in (".mp4",".mov",".webm",".mkv",".m4v"))>=30:
            output.append(dict(row,download_status="library_limit"));continue
        try:
            with tempfile.TemporaryDirectory(prefix="research-",dir=inbox) as tmp:
                path,title=download_reference(url,tmp)
                target=inbox/(short+path.suffix)
                # Atomic rename on the same volume; never overwrite existing reference.
                if not target.exists():os.replace(path,target)
                output.append(dict(row,file=target.name,download_status="saved"))
        except Exception as exc:
            output.append(dict(row,download_status="error",error=str(exc)[:240]))
    return output

def main():
    load_dotenv(HERE/".env")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",metavar="USERNAME")
    p.add_argument("--group",choices=["sales","niche","all"],default="all")
    p.add_argument("--username",action="append",default=[],help="Override candidate handles")
    p.add_argument("--limit",type=int,choices=range(1,51),default=25,metavar="1..50")
    p.add_argument("--top",type=int,choices=range(1,4),default=2)
    p.add_argument("--direct",action="store_true",help="Explicitly use existing Mac Meta credentials instead of Render")
    p.add_argument("--download",action="store_true",help="Download selected videos locally only if you have permission")
    args=p.parse_args()
    from marketing_business_discovery_v1 import discover
    fetch=discover if args.direct else bridge
    if args.probe:
        result=fetch(args.probe.lstrip("@"),args.limit)
        print(json.dumps({k:v for k,v in result.items() if k!="media"},ensure_ascii=False,indent=2))
        print("RETURNED MEDIA:",len(result["media"]));return
    root=Path(os.getenv("MOBILE_VIDEO_DATA_DIR",str(HERE/"data"/"mobile-video"))).resolve()
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder=root/"research"/stamp;folder.mkdir(parents=True,exist_ok=True)
    groups={"custom":args.username} if args.username else {k:v for k,v in SEEDS.items() if args.group in ("all",k)}
    results=[]
    for group,names in groups.items():
        for username in dict.fromkeys(n.lstrip("@") for n in names):
            print("DISCOVERY:",group,username,flush=True)
            try:
                profile=fetch(username,args.limit)
                selected=ranked(profile,args.top)
                if args.download:selected=download_rows(root,group,username,selected)
                result={"group":group,"profile":profile,"selected":selected}
                print("OK:",len(profile["media"]),"media;",len(selected),"selected",flush=True)
            except Exception as exc:
                result={"group":group,"username":username,"error":str(exc)[:240]}
                print("ERROR:",result["error"],flush=True)
            results.append(result)
            save_json(folder/"discovery.json",{"ranking":"likes + comments within returned sample and account","results":results})
    print("REPORT:",folder/"discovery.json",flush=True)
    print("NEXT: Analyze the reference folder in AI Video; metadata is not proof of sales.")
    if not any("profile" in r for r in results):raise SystemExit(1)

if __name__=="__main__":
    main()
