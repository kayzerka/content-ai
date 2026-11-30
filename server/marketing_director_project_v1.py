"""Versioned source-linked edit decisions and output event manifests.

SQLite is authoritative; never write into the immutable source asset.
A rendered derivative is explicitly associated with one saved plan version.
"""
import json
from datetime import datetime, timezone

from fastapi import HTTPException


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_director_plan_v1 (
        campaign_id TEXT NOT NULL, content_id TEXT NOT NULL, revision INTEGER NOT NULL,
        version INTEGER NOT NULL, source_id TEXT NOT NULL, payload TEXT NOT NULL,
        created_at TEXT NOT NULL, PRIMARY KEY(campaign_id,content_id,revision,version))""")
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_director_cut_v1 (
        campaign_id TEXT NOT NULL, content_id TEXT NOT NULL, revision INTEGER NOT NULL,
        asset_id TEXT NOT NULL, source_id TEXT NOT NULL, plan_version INTEGER NOT NULL,
        manifest TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY(campaign_id,content_id,revision,asset_id))""")


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(payload):
    return json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(",",":"))


def read_plan(db,cid,tid,revision,version=None):
    rows=db.execute("""SELECT version,source_id,payload,created_at FROM marketing_director_plan_v1
        WHERE campaign_id=? AND content_id=? AND revision=? ORDER BY version DESC""",
        (cid,tid,revision)).fetchall()
    history=[{"version":r[0],"source_id":r[1],"created_at":r[3]} for r in rows]
    selected=next((r for r in rows if version is None or r[0]==version),None)
    if version is not None and selected is None:
        raise HTTPException(404,"director_plan_version_not_found")
    return {"latest_version":history[0]["version"] if history else 0,"history":history,
            "plan":dict(json.loads(selected[2]),version=selected[0],asset_id=selected[1],
                        revision=revision) if selected else None}


def save_plan(db,cid,tid,revision,source_id,payload,expected_version):
    # Caller owns an IMMEDIATE transaction, including campaign/revision checks.
    current=db.execute("""SELECT COALESCE(MAX(version),0) FROM marketing_director_plan_v1
        WHERE campaign_id=? AND content_id=? AND revision=?""",(cid,tid,revision)).fetchone()[0]
    if current!=expected_version:
        raise HTTPException(409,"director_plan_version_conflict")
    if current:
        previous=read_plan(db,cid,tid,revision,current)["plan"]
        if previous["asset_id"]==source_id and all(previous.get(k)==v for k,v in payload.items()):
            return current
    version=current+1
    db.execute("INSERT INTO marketing_director_plan_v1 VALUES(?,?,?,?,?,?,?)",
               (cid,tid,revision,version,source_id,encode(payload),now()))
    return version


def make_cues(mapping, words, captions, duration):
    """Output frame clock from exact cut map and newly observed speech."""
    frames=mapping[-1]["output_end_frame"]
    if abs(duration-frames/30)>.12:
        raise ValueError("director_cues_duration_mismatch")
    events=[]
    for i,clip in enumerate(mapping):
        events.append({"id":f"cut-{i}","kind":"cut","frame":clip["output_start_frame"],
                       "source_frame":clip["source_start_frame"],"time":clip["output_start_frame"]/30})
    for i,word in enumerate(words):
        start,end=float(word["start"]),float(word["end"])
        if not 0<=start<end<=duration+1e-6:
            raise ValueError("director_cues_word_invalid")
        events.append({"id":f"word-{i}","kind":"word","frame":min(frames-1,round(start*30)),
                       "time":start,"end":end,"text":word["text"]})
    for i,caption in enumerate(captions):
        start,end=float(caption["start"]),float(caption["end"])
        if not 0<=start<end<=duration+1e-6:
            raise ValueError("director_cues_caption_invalid")
        events.append({"id":f"caption-{i}","kind":"caption","frame":min(frames-1,round(start*30)),
                       "time":start,"end":end,"text":caption["text"]})
    events.sort(key=lambda e:(e["time"],e["kind"],e["id"]))
    return {"schema_version":1,"fps":30,"duration_frames":frames,"duration":duration,
            "clips":mapping,"events":events}


def save_cut(db,cid,tid,revision,asset_id,source_id,version,manifest):
    db.execute("INSERT INTO marketing_director_cut_v1 VALUES(?,?,?,?,?,?,?,?)",
               (cid,tid,revision,asset_id,source_id,version,encode(manifest),now()))


def list_cuts(db,cid,tid,revision):
    rows=db.execute("""SELECT asset_id,source_id,plan_version,manifest FROM marketing_director_cut_v1
        WHERE campaign_id=? AND content_id=? AND revision=? ORDER BY created_at DESC""",
        (cid,tid,revision)).fetchall()
    return [dict(json.loads(r[3]),asset_id=r[0],source_asset_id=r[1],plan_version=r[2],
                 revision=revision) for r in rows]


def carry_first_revision(db,cid,tid):
    # Do not recreate any private/public media references here.
    for table in ("marketing_director_plan_v1","marketing_director_cut_v1"):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            continue
        if table=="marketing_director_plan_v1":
            db.execute("""INSERT OR IGNORE INTO marketing_director_plan_v1
                SELECT campaign_id,content_id,1,version,source_id,payload,created_at
                FROM marketing_director_plan_v1 WHERE campaign_id=? AND content_id=? AND revision=0""",(cid,tid))
        else:
            db.execute("""INSERT OR IGNORE INTO marketing_director_cut_v1
                SELECT campaign_id,content_id,1,asset_id,source_id,plan_version,manifest,created_at
                FROM marketing_director_cut_v1 WHERE campaign_id=? AND content_id=? AND revision=0""",(cid,tid))
