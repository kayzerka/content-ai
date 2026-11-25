"""Read-only Instagram insights collector, explicitly enabled."""
import os
import logging
from datetime import datetime, timezone
import requests
from marketing_campaign_analytics_v1 import schema, record_snapshot, WINDOWS

log=logging.getLogger(__name__)

def collect(connect, limit=20):
    if os.getenv("MARKETING_INSTAGRAM_INSIGHTS_ENABLED","0")!="1":
        return 0
    token=os.getenv("IG_ACCESS_TOKEN","").strip()
    account=os.getenv("IG_USER_ID","").strip()
    if not token or not account:
        return 0
    db=connect()
    try:
        schema(db)
        rows=db.execute("""SELECT p.id,a.external_id,a.finished_at FROM marketing_publication_v1 p
          JOIN marketing_publication_attempt_v1 a ON a.publication_id=p.id
          WHERE p.platform='instagram' AND p.status='PUBLISHED' AND a.external_id IS NOT NULL
          AND a.finished_at IS NOT NULL AND a.account_id=? ORDER BY a.finished_at""",(account,)).fetchall()
        jobs=[]
        for pid,external,finished in rows:
            age=(datetime.now(timezone.utc)-datetime.fromisoformat(finished)).total_seconds()/3600
            existing={r[0] for r in db.execute("SELECT window_hours FROM marketing_metric_snapshot_v1 WHERE publication_id=?",(pid,))}
            due=[w for w in WINDOWS if w<=age<w+min(1,w/4) and w not in existing]
            if due and str(external).isdigit():
                jobs.append((pid,external,max(due)))
        count=0
        for pid,external,window in jobs[:limit]:
            try:
                def fetch(suffix,params):
                    r=requests.get("https://graph.facebook.com/v25.0/"+str(external)+suffix,
                        headers={"Authorization":"Bearer "+token},params=params,timeout=20)
                    data=r.json()
                    return data if r.ok and "error" not in data else {}
                def integer(value):
                    return value if type(value) is int and value>=0 else None
                fields=fetch("",{"fields":"id,like_count,comments_count"})
                if str(fields.get("id"))!=str(external):
                    continue
                metrics={"likes":integer(fields.get("like_count")),"comments":integer(fields.get("comments_count"))}
                for provider,key in (("reach","reach"),("views","views"),("saved","saves"),("shares","shares")):
                    data=fetch("/insights",{"metric":provider})
                    for metric in data.get("data",[]):
                        if metric.get("name")==provider:
                            values=metric.get("values") or []
                            metrics[key]=integer(values[0].get("value")) if len(values)==1 else None
                record_snapshot(db,pid,window,metrics,"instagram_graph_v25",datetime.now(timezone.utc).isoformat())
                count+=1
            except Exception as exc:
                log.warning("Instagram insights unavailable: %s",type(exc).__name__)
        return count
    finally:
        db.close()
