"""Prepare an offline review bundle for ChatGPT. Never calls DeepSeek or Meta.
Only an explicitly requested missing public reference can be downloaded.
"""
import argparse
import io
import json
import os
import zipfile
from pathlib import Path
from dotenv import load_dotenv
from PIL import Image
from mobile_reference_links_v1 import inspect_reference,download_reference,normalize_url
from mobile_competitor_research_v1 import ranked
from mobile_video_vision_v1 import contact_sheets

HERE=Path(__file__).resolve().parent

def main():
    load_dotenv(HERE/".env")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",required=True,type=Path)
    p.add_argument("--manual",action="append",default=[],help="Existing local reference filename")
    p.add_argument("--download",action="store_true",help="Allow downloading missing selected public references")
    p.add_argument("--max-per-group",type=int,choices=(1,2),default=1)
    args=p.parse_args()
    root=Path(os.getenv("MOBILE_VIDEO_DATA_DIR",str(HERE/"data"/"mobile-video"))).resolve()
    inbox=root/"reference-inbox"/"common"
    report=json.loads(args.report.read_text(encoding="utf-8"))
    chosen=[]
    for group in ("sales","niche"):
        accounts=[]
        for r in report.get("results",[]):
            if r.get("group")!=group or not r.get("profile"):continue
            profile=r["profile"]
            candidates=ranked(profile,args.max_per_group,group)
            if candidates:accounts.append((profile.get("followers") or 0,r.get("username"),candidates))
        if accounts:
            _,name,rows=max(accounts,key=lambda x:x[0])
            for row in rows:
                chosen.append(dict(row,group=group,username=name))
    for name in args.manual:
        if Path(name).name!=name:p.error("Manual reference must be a filename")
        chosen.append({"file":name,"group":"manual"})
    target=root/"research"/"chatgpt-review.zip"
    target.parent.mkdir(parents=True,exist_ok=True)
    manifest={"note":"Rows contain three consecutive source frames, left to right. Times are external metadata, not on the images. No paid API was called.","videos":[]}
    with zipfile.ZipFile(target,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for i,row in enumerate(chosen,1):
            row=dict(row)
            path=inbox/row["file"] if row.get("file") else None
            try:
                if path is None:
                    url=normalize_url(row["permalink"])
                    key=url.rstrip("/").rsplit("/",1)[-1]
                    path=next((x for x in inbox.glob(key+".*") if x.suffix.lower() in (".mp4",".mov",".webm",".mkv",".m4v")),None)
                    if path is None and args.download:
                        import tempfile
                        with tempfile.TemporaryDirectory(dir=inbox) as tmp:
                            source,_=download_reference(url,tmp)
                            path=inbox/(key+source.suffix)
                            if not path.exists():os.replace(source,path)
                if path is None or not path.is_file():raise ValueError("reference file unavailable")
                duration,has_audio=inspect_reference(path)
                row.update(file=path.name,duration=duration,has_audio=has_audio,transcript="",sheets=[])
                if has_audio:
                    try:
                        from marketing_ai_video_v1 import analyze_file
                        words=analyze_file(path,"turbo")["words"]
                        row["transcript"]=" ".join(str(w["text"]) for w in words)
                        row["words"]=words
                    except Exception as exc:row["transcript_error"]=str(exc)[:180]
                # Four windows per image; timecodes are stored separately.
                batch=[]
                def flush():
                    if not batch:return
                    image=Image.new("RGB",(576,368*len(batch)),"#171717")
                    for j,(_,jpeg) in enumerate(batch):
                        with Image.open(io.BytesIO(jpeg)) as im:image.paste(im,(0,j*368))
                    stream=io.BytesIO();image.save(stream,"JPEG",quality=90)
                    name=f"video_{i:02d}/sheet_{len(row['sheets'])+1:02d}.jpg"
                    z.writestr(name,stream.getvalue())
                    row["sheets"].append({"path":name,"times":[t for t,_ in batch]})
                    batch.clear()
                for times,jpeg in contact_sheets(path,duration,max_windows=90):
                    batch.append((times,jpeg))
                    if len(batch)==4:flush()
                flush()
                print("READY:",path.name,len(row["sheets"]),"sheets",flush=True)
            except Exception as exc:
                row["error"]=str(exc)[:240]
                print("ERROR:",row.get("file",row.get("permalink")),row["error"],flush=True)
            manifest["videos"].append(row)
        z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
    print("UPLOAD:",target,flush=True)

if __name__=="__main__":
    main()
