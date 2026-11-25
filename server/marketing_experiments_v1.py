"""Observational A/B comparisons; no randomization or automatic publishing."""
import json
from uuid import uuid4
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from marketing_campaign_analytics_v1 import schema as analytics_schema, WINDOWS
from marketing_campaign_core_v1 import read, now
from marketing_campaign_content_v1 import get

class Experiment(BaseModel):
    hypothesis:str=Field(min_length=1,max_length=2000)
    dimension:Literal["hook","creative","format","cta","time"]
    content_a:str
    content_b:str
    metric:Literal["likes","comments","shares","saves","clicks","views"]
    window_hours:int=24

def schema(db):
    analytics_schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_experiment_v1 (
      id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,definition_json TEXT NOT NULL,
      created_at TEXT NOT NULL)""")

def evaluate(db,cid,definition):
    results=[]
    for label in ("a","b"):
        tid=definition["content_"+label]
        rev=definition["revision_"+label]
        rows=db.execute("""SELECT p.id,s.metrics_json FROM marketing_publication_v1 p
          JOIN marketing_metric_snapshot_v1 s ON s.publication_id=p.id
          WHERE p.campaign_id=? AND p.content_id=? AND p.content_revision=?
          AND p.status='PUBLISHED' AND s.window_hours=?""",
          (cid,tid,rev,definition["window_hours"])).fetchall()
        valid=[]
        for row in rows:
            m=json.loads(row[1])
            if m.get("reach") is not None and m["reach"]>0 and m.get(definition["metric"]) is not None:
                valid.append((m[definition["metric"]],m["reach"]))
        reach=sum(v[1] for v in valid)
        results.append({"variant":label.upper(),"samples":len(valid),"reach":reach,
            "rate":sum(v[0] for v in valid)/reach if reach else None})
    return {"variants":results,"winner":None,"status":"DESCRIPTIVE_ONLY" if all(v["samples"] for v in results) else "INSUFFICIENT_DATA",
        "randomized":False,"automatic_changes":False}

def register(router,auth,connect):
    @router.post("/marketing/v1/campaigns/{cid}/experiments",dependencies=[Depends(auth)])
    def create(cid:str,body:Experiment):
        db=connect()
        try:
            schema(db)
            with db:
                db.execute("BEGIN IMMEDIATE")
                c=read(db,cid)
                if c["product_stale"] or body.window_hours not in WINDOWS or body.content_a==body.content_b:
                    raise HTTPException(422,"invalid_experiment")
                a,b=get(db,cid,body.content_a),get(db,cid,body.content_b)
                if min(a["revision"],b["revision"])<1 or any(a["brief"][k]!=b["brief"][k] for k in ("platform","product_id")):
                    raise HTTPException(422,"incomparable_variants")
                definition=dict(body.model_dump(),revision_a=a["revision"],revision_b=b["revision"])
                eid=uuid4().hex
                db.execute("INSERT INTO marketing_experiment_v1 VALUES(?,?,?,?)",(eid,cid,json.dumps(definition,ensure_ascii=False),now()))
                return {"id":eid,"definition":definition,"outbound":False}
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/experiments",dependencies=[Depends(auth)])
    def listing(cid:str):
        db=connect()
        try:
            schema(db)
            read(db,cid)
            return [{"id":r[0],"definition":json.loads(r[1]),"result":evaluate(db,cid,json.loads(r[1]))}
                for r in db.execute("SELECT id,definition_json FROM marketing_experiment_v1 WHERE campaign_id=? ORDER BY created_at",(cid,))]
        finally: db.close()
