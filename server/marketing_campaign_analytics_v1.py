"""Read-only campaign analytics and internal provider snapshot ingestion."""
import json
from datetime import datetime, timezone
from fastapi import Depends
from marketing_publication_worker_v1 import schema as worker_schema
from marketing_campaign_core_v1 import read

METRICS=("impressions","reach","views","likes","comments","shares","saves","clicks")
WINDOWS=(1,6,24,48,72,168,720)

def schema(db):
    worker_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_metric_snapshot_v1 (
        publication_id TEXT NOT NULL, window_hours INTEGER NOT NULL,
        observed_at TEXT NOT NULL, source TEXT NOT NULL, metrics_json TEXT NOT NULL,
        PRIMARY KEY(publication_id,window_hours))""")

def record_snapshot(db, publication_id, window_hours, metrics, source, observed_at):
    if window_hours not in WINDOWS or not source.strip():
        raise ValueError("invalid_snapshot_metadata")
    stamp=datetime.fromisoformat(observed_at)
    if stamp.tzinfo is None or stamp>datetime.now(timezone.utc):
        raise ValueError("invalid_observation_time")
    if not isinstance(metrics,dict) or set(metrics)-set(METRICS):
        raise ValueError("unsupported_metrics")
    values={k:metrics.get(k) for k in METRICS}
    if any(v is not None and (type(v) is not int or v<0) for v in values.values()):
        raise ValueError("invalid_metric_value")
    schema(db)
    with db:
        row=db.execute("""SELECT a.finished_at FROM marketing_publication_v1 p
            JOIN marketing_publication_attempt_v1 a ON a.publication_id=p.id
            WHERE p.id=? AND p.status='PUBLISHED' AND a.external_id IS NOT NULL""",(publication_id,)).fetchone()
        if not row or not row[0]:
            raise ValueError("publication_not_confirmed")
        age=(stamp-datetime.fromisoformat(row[0])).total_seconds()/3600
        if age<window_hours:
            raise ValueError("snapshot_window_not_reached")
        db.execute("""INSERT INTO marketing_metric_snapshot_v1 VALUES(?,?,?,?,?)
            ON CONFLICT(publication_id,window_hours) DO UPDATE SET
            observed_at=excluded.observed_at,source=excluded.source,metrics_json=excluded.metrics_json
            WHERE excluded.observed_at>marketing_metric_snapshot_v1.observed_at""",
            (publication_id,window_hours,stamp.astimezone(timezone.utc).isoformat(),source,json.dumps(values)))

def report(db,cid):
    schema(db)
    campaign=read(db,cid)
    publications=[]
    for p in db.execute("SELECT * FROM marketing_publication_v1 WHERE campaign_id=? ORDER BY scheduled_utc",(cid,)).fetchall():
        item=dict(p)
        snapshots={r[0]:{"observed_at":r[1],"source":r[2],"metrics":json.loads(r[3])} for r in db.execute(
            "SELECT window_hours,observed_at,source,metrics_json FROM marketing_metric_snapshot_v1 WHERE publication_id=?",(p["id"],))}
        item["snapshots"]=[dict(window_hours=w,**snapshots[w]) if w in snapshots else
            {"window_hours":w,"observed_at":None,"source":None,"metrics":{k:None for k in METRICS}} for w in WINDOWS]
        publications.append(item)
    return {"campaign_id":cid,"status":campaign["status"],"publications":publications,
            "confirmed_publications":sum(p["status"]=="PUBLISHED" for p in publications),
            "attribution_available":False}

def register(router,auth,connect):
    @router.get("/marketing/v1/campaigns/{cid}/analytics",dependencies=[Depends(auth)])
    def analytics(cid:str):
        db=connect()
        try:
            return report(db,cid)
        finally:
            db.close()
