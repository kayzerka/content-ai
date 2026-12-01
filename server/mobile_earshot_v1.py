"""Recorded SFX: library -> Openverse -> actual Earshot -> shared frame cues."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from mobile_earshot_numerics_v1 import NUMERICS_CONTRACT

HERE=Path(__file__).resolve().parent
RUNTIME=Path(os.environ.get("MOBILE_EARSHOT_HOME",str(HERE/"mobile_earshot"/".runtime")))
PIN="7a7f7c5c70d4a763a1eca4b3666af7c77e313f97"
QUERIES={"hit":"a short deep soft percussive impact", "pop":"a single short soft cork pop or bubble pop",
         "ding":"a single clean short bell chime", "whoosh":"a fast short airy swish of moving air"}
SEARCH={"hit":"recorded impact hit","pop":"cork bubble pop","ding":"bell chime ding","whoosh":"air swish whoosh"}
SAFE_HOSTS={"cdn.freesound.org","freesound.org","upload.wikimedia.org","archive.org","www.archive.org",
            "media.freesound.org","audio.freesound.org","www.freesound.org"}
MAX_BYTES=20_000_000

def runtime_python():
    return Path(os.environ.get("MOBILE_EARSHOT_PYTHON",str(RUNTIME/"venv/bin/python")))

def status():
    py=runtime_python()
    try:
        marker=json.loads((RUNTIME/"verified.json").read_text())
        verified=py.is_file() and marker.get("pin")==PIN and marker.get("python")==str(py.resolve()) and marker.get("numerics",{}).get("contract")==NUMERICS_CONTRACT
    except (OSError,ValueError):
        verified=False
    return {"installed":py.is_file(),"verified":verified,"engine":"earshot","pin":PIN}

def run_worker(job):
    if not status()["verified"]:
        raise RuntimeError("Earshot listening models не перевірені. Запустіть bash server/setup_mobile_earshot_v1.sh.")
    with tempfile.TemporaryDirectory(prefix="earshot-job-") as directory:
        root=Path(directory);request=root/"request.json";output=root/"result.json"
        request.write_text(json.dumps(job,ensure_ascii=False),encoding="utf-8")
        env={**os.environ,"EARSHOT_THREADS":os.environ.get("EARSHOT_THREADS","3"),"CUDA_VISIBLE_DEVICES":"","MOBILE_EARSHOT_HOME":str(RUNTIME)}
        proc=subprocess.run([str(runtime_python()),str(HERE/"mobile_earshot_worker_v1.py"),str(request),str(output)],
            capture_output=True,text=True,timeout=3600,env=env)
        if proc.returncode or not output.is_file():
            raise RuntimeError("Earshot listening failed: "+proc.stderr[-1200:])
        return json.loads(output.read_text(encoding="utf-8"))

def write_json(path,value):
    temp=path.with_name(path.name+"."+uuid4().hex+".tmp")
    try:
        temp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def eligible(row):
    return (re.fullmatch(r"[a-f0-9]{32}",str(row.get("id",""))) and
        row.get("license") in ("CC0","CC BY","own") and
        (row.get("license")!="CC BY" or (row.get("author") and row.get("url","").startswith("https://"))))

def download_url(url):
    p=urlsplit(url)
    return (p.scheme=="https" and not p.username and not p.password and p.port in (None,443)
        and (p.hostname in SAFE_HOSTS or bool(p.hostname and re.fullmatch(r"ia[0-9]+[a-z0-9]*\.archive\.org",p.hostname))))

def openverse_candidates(kind,dest):
    """Fetch actual media, never run download helpers or follow arbitrary URLs."""
    import requests
    from mobile_video_editorial_v1 import normalize_sound
    rows=[]
    with requests.Session() as session:
        session.trust_env=False
        response=session.get("https://api.openverse.org/v1/audio/",params={"q":SEARCH[kind],
            "license":"cc0,by","category":"sound_effect","page_size":20},timeout=(5,25),allow_redirects=False)
        if response.status_code==429:
            return []
        response.raise_for_status()
        for row in response.json()["results"]:
            if len(rows)>=5:break
            lic=row.get("license");author=row.get("creator") or ""
            landing=row.get("foreign_landing_url") or row.get("url") or ""
            url=row.get("url") or ""
            if lic not in ("cc0","by") or (lic=="by" and not author) or not landing.startswith("https://"):
                continue
            try:
                if not download_url(url):continue
            except ValueError:
                continue
            key=uuid4().hex;raw=dest/(key+".download");wav=dest/(key+".wav")
            try:
                with session.get(url,timeout=(5,20),stream=True,allow_redirects=False) as media:
                    if media.status_code!=200:continue
                    kind_header=media.headers.get("content-type","").split(";")[0].lower()
                    if not (kind_header.startswith("audio/") or kind_header in ("application/octet-stream","application/ogg")):
                        continue
                    size=0
                    with raw.open("wb") as stream:
                        for chunk in media.iter_content(65536):
                            size+=len(chunk)
                            if size>MAX_BYTES:raise ValueError("sound too large")
                            stream.write(chunk)
                metrics=normalize_sound(raw,wav)
                rows.append(dict(id=key,kind=kind,name=(row.get("title") or kind)[:120],
                    author=author[:200],license="CC BY" if lic=="by" else "CC0",
                    url=landing[:1000],license_url=row.get("license_url") or "",
                    openverse_id=row.get("id"),**metrics))
            except (OSError,ValueError,requests.RequestException,subprocess.SubprocessError):
                wav.unlink(missing_ok=True)
            finally:
                raw.unlink(missing_ok=True)
    return rows

def choose(query,rows,root,*,runner=run_worker):
    choices={str((root/(r["id"]+".wav")).resolve()):r for r in rows if eligible(r) and (root/(r["id"]+".wav")).is_file()}
    if not choices:return None,{"query":query,"results":[]}
    result=runner({"operation":"rank","groups":{"event":{"query":query,"paths":list(choices)}}})["event"]
    for row in result["results"]:
        path=str(Path(row["path"]).resolve())
        if path in choices and row.get("verdict") in ("strong","plausible") and row.get("realness",{}).get("verdict")=="real or pro-produced":
            return choices[path],result
    return None,result

def design_soundtrack(events,sounds,root,duration,folder,*,runner=run_worker,fetcher=openverse_candidates):
    """Choose one genuinely heard candidate for each distinct sound description.
    Only accepted assets enter the persistent sound library. No duration-only or synthetic fallback."""
    from mobile_video_editorial_v1 import sound_tracks
    if root is None:raise ValueError("sound library is not configured")
    root=Path(root);root.mkdir(exist_ok=True,parents=True)
    events=[e for e in events if e.get("sound") in QUERIES and e["start_frame"]/30<duration]
    if not events:return [],[],[],[]
    library=list(sounds)
    cache={};tracks=[];credits=[];missing=set();audit=[]
    with tempfile.TemporaryDirectory(prefix="openverse-",dir=folder) as temp:
        dest=Path(temp);downloaded={}
        for event in events:
            kind=event["sound"];query=event.get("sound_query") or QUERIES[kind]
            key=(kind,query)
            if key not in cache:
                chosen,report=choose(query,[r for r in library if r.get("kind")==kind],root,runner=runner)
                logs={"library":report}
                if not chosen:
                    if kind not in downloaded:
                        try:
                            downloaded[kind]=fetcher(kind,dest)
                        except Exception as exc:
                            downloaded[kind]=[]
                            logs["openverse_error"]=str(exc)[:300]
                    chosen,report=choose(query,downloaded[kind],dest,runner=runner)
                    logs["openverse"]=report
                    if chosen:
                        import shutil
                        source=dest/(chosen["id"]+".wav");target=root/source.name
                        shutil.copyfile(source,target)
                        library.append(chosen)
                        write_json(root/"index.json",library)
                cache[key]=(chosen,logs)
            chosen,logs=cache[key]
            audit.append({"frame":event["start_frame"],"kind":kind,"query":query,"selected":chosen,"analysis":logs})
            if not chosen:
                missing.add(kind)
                continue
            extra,used,not_found=sound_tracks([event],[chosen],root,duration)
            tracks.extend(extra);missing.update(not_found)
            for item in used:
                if item not in credits:credits.append(item)
    key=hashlib.sha256(json.dumps(events,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
    write_json(folder/("earshot-selection-"+key+".json"),audit)
    return tracks,credits,sorted(missing),audit

def review_mix(output,events,folder,*,runner=run_worker):
    cue_file=folder/(output.stem+"-sound-cues.json")
    write_json(cue_file,{"fps":30,"events":[{"id":f"{e['sound']}_{i}","kind":e["sound"],"frame":e["start_frame"]} for i,e in enumerate(events) if e.get("sound")]})
    data=runner({"operation":"timeline","path":str(output),"cues":str(cue_file)})
    path=folder/(output.stem+"-earshot.json")
    write_json(path,data)
    return {"engine":"earshot","report":path.name,"summary":data.get("summary"),"loudness":data.get("loudness"),"sync":data.get("sync"),"model_calls":data.get("model_calls")}
