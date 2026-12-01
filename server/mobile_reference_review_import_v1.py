"""Import the explicitly reviewed four public reference sources. No model/API calls.
The review archive has frame times and source metadata but no full-video checksum.
Match local filenames, duration and sampled timestamps before assigning local file IDs.
"""
import argparse
import json
import os
import zipfile
from pathlib import Path
from dotenv import load_dotenv
from mobile_reference_library_v1 import file_identity,DESIGN_VERSION
from mobile_reference_links_v1 import inspect_reference
from mobile_video_vision_v1 import valid_design_event
from mobile_earshot_v1 import write_json

HERE=Path(__file__).resolve().parent
REVIEW=HERE/"mobile_reference_reviews"/"20261201-chatgpt.json"

def import_review(root,bundle,review=REVIEW):
    root=Path(root)
    data=json.loads(Path(review).read_text(encoding="utf-8"))
    if data["design_version"]!=DESIGN_VERSION:raise ValueError("review design version mismatch")
    with zipfile.ZipFile(bundle) as z:
        manifest=json.loads(z.read("manifest.json"))
    sources={x["file"]:x for x in manifest["videos"] if x.get("file") and not x.get("error")}
    refs=root/"references";refs.mkdir(parents=True,exist_ok=True)
    inbox=root/"reference-inbox"/"common"
    prepared=[]
    for r in data["videos"]:
        name=r["file"]
        if Path(name).name!=name:raise ValueError("invalid review filename")
        source=sources.get(name)
        path=inbox/name
        if not source or not path.is_file() or path.is_symlink():raise ValueError("missing reviewed source: "+name)
        duration,has_audio=inspect_reference(path)
        if abs(duration-r["duration"])>.1 or abs(duration-source["duration"])>.1 or has_audio!=source["has_audio"]:
            raise ValueError("review source duration/audio mismatch: "+name)
        windows=[ts for sheet in source["sheets"] for ts in sheet["times"]]
        samples=[t for ts in windows for t in ts]
        if len(windows)!=r["windows"]:raise ValueError("review sample count mismatch: "+name)
        for e in r["events"]:
            if not valid_design_event(e) or not any(abs(e["time"]-t)<.015 for t in samples):
                raise ValueError("invalid reviewed event: "+name+" "+str(e["time"]))
        key=file_identity(path,"common")
        dest=refs/(key+".json")
        old=json.loads(dest.read_text(encoding="utf-8")) if dest.is_file() else {}
        entry=dict(old,id=key,name=name,group="common",local_reference=True,duration=duration,
            has_audio=has_audio,review_role=r["role"],review_styles=r["styles"],review_guidance=r["guidance"],
            vision={"status":"analyzed","design_version":DESIGN_VERSION,"provider":"chatgpt_manual",
                    "quality":"specific_observations","sampled_windows":len(windows),
                    "sampling_interval_seconds":round(duration/len(windows),3),"events":r["events"]},
            research_status="analyzed",research_provider="chatgpt_manual",
            research_source={"group":r["group"],"username":r.get("username"),"public_interactions":r.get("public_interactions")},
            research_observations=r["observations"],review_note=data["review_note"])
        if source.get("permalink"):entry["source_url"]=source["permalink"]
        prepared.append((dest,entry))
    if len(set(refs.glob("*.json"))|{p for p,_ in prepared})>30:raise ValueError("Reference library limit reached")
    for dest,entry in prepared:
        write_json(dest,entry)
        print("IMPORTED:",entry["name"],"events:",len(entry["vision"]["events"]),"principles:",len(entry["research_observations"]))
    return len(prepared)

def main():
    load_dotenv(HERE/".env")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle",required=True,type=Path)
    args=p.parse_args()
    root=Path(os.getenv("MOBILE_VIDEO_DATA_DIR",str(HERE/"data"/"mobile-video"))).resolve()
    print("IMPORTED TOTAL:",import_review(root,args.bundle))
    print("PAID API CALLS: 0")
if __name__=="__main__":main()
