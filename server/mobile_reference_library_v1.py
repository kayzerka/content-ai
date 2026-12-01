"""Read-only local reference inbox; compact evidence for original scenes."""
import hashlib
from pathlib import Path

VIDEO_SUFFIXES={".mp4",".mov",".m4v",".webm",".mkv"}
MAX_BYTES=500_000_000
from mobile_video_vision_v1 import DESIGN_VERSION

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
    from mobile_video_vision_v1 import usable_design,valid_design_event
    style=style or {}
    explicit=set(style.get("reference_ids") or [])
    sid=style.get("id")
    eligible=[r for r in rows if r.get("id") in explicit] if explicit else [
        r for r in rows if r.get("group","common") in ("common",sid)]
    eligible=[r for r in eligible if usable_design(r.get("vision") or {})]
    # Curated profiles retain their style applicability; explicit selection overrides it.
    if not explicit:
        eligible=[r for r in eligible if not r.get("review_styles") or sid in r["review_styles"] or not sid]
    eligible.sort(key=lambda r:(r.get("group")!=sid,(r.get("vision") or {}).get("provider")!="chatgpt_manual",
          -int((r.get("vision") or {}).get("design_version",0)),r.get("id","")))
    # Preserve the selected style and mix research categories with manual design examples.
    if not explicit:
        groups=[ [r for r in eligible if r.get("group")==sid and sid!="common"],
                 [r for r in eligible if r.get("group","common")=="common" and not r.get("research_source")],
                 [r for r in eligible if (r.get("research_source") or {}).get("group")=="sales"],
                 [r for r in eligible if (r.get("research_source") or {}).get("group")=="niche"],
                 [r for r in eligible if (r.get("research_source") or {}).get("group")=="custom"]]
        mixed=[];seen=set()
        for i in range(6):
            for g in groups:
                if i<len(g) and g[i]["id"] not in seen:
                    mixed.append(g[i]);seen.add(g[i]["id"])
        eligible=mixed+[r for r in eligible if r["id"] not in seen]
    result=[]
    for row in eligible[:6]:
        v=row["vision"]
        events=[e for e in v.get("events",[]) if valid_design_event(e)]
        if len(events)>4:
            events=[events[round(i*(len(events)-1)/3)] for i in range(4)]
        result.append({"reference_id":row["id"],"group":row.get("group","common"),
          "scene_seconds":row.get("median_scene_seconds"),"words_per_minute":row.get("words_per_minute"),
          "speech_fraction":row.get("speech_fraction"),"lufs":row.get("lufs"),
          "sampled_windows":v.get("sampled_windows",0),
          **({"role":row["review_role"],"guidance":row.get("review_guidance","")} if row.get("review_role") else {}),
          "techniques":[{"technique":e["technique"],"time":e.get("time"),"evidence":str(e.get("evidence",""))[:300],
                         "position":e["position"],"appearance":e["appearance"],"typography":e["typography"],"motion":e["motion"],"asset_requirement":e.get("asset_requirement","unspecified")} for e in events]})
    return result

def research_context(rows):
    """Reusable observed principles only; no verbatim source captions in generation."""
    buckets={}
    for row in rows:
        if row.get("research_status")!="analyzed":continue
        source=row.get("research_source") or {}
        group=source.get("group")
        if group not in ("sales","niche","custom"):continue
        for obs in row.get("research_observations",[])[:3]:
            if isinstance(obs,dict) and isinstance(obs.get("principle"),str):
                buckets.setdefault(group,[]).append({"reference_id":row["id"],"category":obs.get("category"),
                    "principle":obs["principle"][:300]})
    result=[]
    for i in range(6):
        for group in ("sales","niche","custom"):
            if i<len(buckets.get(group,[])):
                result.append(dict(buckets[group][i],group=group))
    return result[:12]
