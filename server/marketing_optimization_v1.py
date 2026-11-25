"""Descriptive optimization, no automatic campaign mutations."""
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import Depends, HTTPException
from marketing_campaign_analytics_v1 import report, WINDOWS
from marketing_campaign_core_v1 import read
from marketing_campaign_content_v1 import get

def summarize(rows):
    groups=defaultdict(list)
    for row in rows:
        for dimension in ("format","hour","product_id"):
            groups[(row["platform"],dimension,str(row[dimension]))].append(row)
    output=[]
    for (platform,dimension,value),items in sorted(groups.items()):
        comparable=[r for r in items if r["reach"] is not None and r["reach"]>0 and r["interactions"] is not None]
        reach=sum(r["reach"] for r in comparable)
        output.append({"platform":platform,"dimension":dimension,"value":value,
            "publications":len(items),"comparable_samples":len(comparable),
            "interaction_rate":sum(r["interactions"] for r in comparable)/reach if reach else None,
            "evidence":"DESCRIPTIVE" if len(comparable)>=5 else "INSUFFICIENT"})
    return output

def analyze(db,cid,window):
    if window not in WINDOWS:
        raise HTTPException(422,"unsupported_window")
    campaign=read(db,cid)
    zone=ZoneInfo(campaign["draft"]["timezone"])
    rows=[]
    for p in report(db,cid)["publications"]:
        if p["status"]!="PUBLISHED": continue
        snapshot=next(s for s in p["snapshots"] if s["window_hours"]==window)
        if snapshot["observed_at"] is None: continue
        brief=get(db,cid,p["content_id"])["brief"]
        m=snapshot["metrics"]
        interactions=[m.get(k) for k in ("likes","comments","shares","saves")]
        rows.append({"platform":brief["platform"],"format":brief["format"],"product_id":brief["product_id"],
            "hour":datetime.fromisoformat(p["scheduled_utc"]).astimezone(zone).hour,
            "reach":m.get("reach"),"interactions":sum(interactions) if all(v is not None for v in interactions) else None})
    groups=summarize(rows)
    recommendations=[]
    for platform in sorted({g["platform"] for g in groups}):
        for dimension in ("format","hour"):
            eligible=[g for g in groups if g["platform"]==platform and g["dimension"]==dimension and g["evidence"]=="DESCRIPTIVE"]
            if len(eligible)>=2:
                best=max(eligible,key=lambda g:g["interaction_rate"])
                worst=min(eligible,key=lambda g:g["interaction_rate"])
                if best["interaction_rate"]>worst["interaction_rate"]:
                    recommendations.append({"action":"TEST_VARIANT","platform":platform,"dimension":dimension,
                        "value":best["value"],"comparison":worst["value"],"evidence":best,
                        "note":"Observational association only; test prospectively before changing strategy."})
    return {"window_hours":window,"timezone":str(zone),"hour_basis":"scheduled_not_actual",
        "samples":len(rows),"groups":groups,"recommendations":recommendations,
        "conversion_attribution_available":False,"automatic_changes":False}

def register(router,auth,connect):
    @router.get("/marketing/v1/campaigns/{cid}/optimization",dependencies=[Depends(auth)])
    def optimization(cid:str,window:int=24):
        db=connect()
        try: return analyze(db,cid,window)
        finally: db.close()
