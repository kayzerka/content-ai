"""Read-only local reference inbox; compact evidence for original scenes."""
import hashlib
from pathlib import Path

VIDEO_SUFFIXES={".mp4",".mov",".m4v",".webm",".mkv"}
MAX_BYTES=500_000_000
DESIGN_VERSION=2

def inbox_files(root,groups):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    for group in groups:
        (root/group).mkdir(exist_ok=True)
    result=[]
    for path in sorted(root.iterdir()):
        if path.is_symlink():continue
        if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES:
            result.append(("common",path))
        elif path.is_dir() and path.name in groups:
            result.extend((path.name,p) for p in sorted(path.iterdir())
                          if not p.is_symlink() and p.is_file() and p.suffix.lower() in VIDEO_SUFFIXES)
    return result

def file_identity(path,group):
    if not 0<path.stat().st_size<=MAX_BYTES:
        raise ValueError("Reference must be between 1 byte and 500 MB")
    digest=hashlib.sha256()
    digest.update(group.encode()+b"\x00")
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()[:32]

def design_context(rows,style):
    from mobile_video_vision_v1 import TECHNIQUES
    style=style or {}
    explicit=set(style.get("reference_ids") or [])
    sid=style.get("id")
    eligible=[r for r in rows if r.get("id") in explicit] if explicit else [
        r for r in rows if r.get("group","common") in ("common",sid)]
    eligible=[r for r in eligible if (r.get("vision") or {}).get("status")=="analyzed"]
    eligible.sort(key=lambda r:(r.get("group")!=sid,-int((r.get("vision") or {}).get("design_version",0)),r.get("id","")))
    result=[]
    for row in eligible[:6]:
        v=row["vision"]
        events=[e for e in v.get("events",[]) if e.get("technique") in TECHNIQUES]
        if len(events)>4:
            events=[events[round(i*(len(events)-1)/3)] for i in range(4)]
        result.append({"reference_id":row["id"],"group":row.get("group","common"),
          "scene_seconds":row.get("median_scene_seconds"),"words_per_minute":row.get("words_per_minute"),
          "speech_fraction":row.get("speech_fraction"),"lufs":row.get("lufs"),
          "sampled_windows":v.get("sampled_windows",0),
          "techniques":[{"technique":e["technique"],"time":e.get("time"),"evidence":str(e.get("evidence",""))[:300]} for e in events]})
    return result
