"""Authenticated, content-bound Instagram staging and one-shot publishing."""
import hashlib
import os
import secrets
import time
import requests
import psycopg
from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field
from meta_outbound_render_v1 import _authorize

router = APIRouter(prefix="/api/ig-publication")
# Only approved combinations of media, caption, account, format and UTC slot.
APPROVED = {'b5ecf8599d3a7b5b6e0510f13fed2f63ecdfe7b7e616f5554c659d1ec4c754ef', '0df5a5e35deb7483d6c7c9ecdaf3a25b4a9880dc5e9746039a6c3ae047fcd5ad'}
TABLE = "meta_private.ig_publication"
BASE = "https://content-ai-ps1k.onrender.com/api/ig-publication"

def connect():
    return psycopg.connect(os.environ["META_QUEUE_DATABASE_URL"],connect_timeout=8)

def setup(db):
    db.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE}(
        job TEXT PRIMARY KEY, due BIGINT, kind TEXT, media BYTEA, ticket TEXT UNIQUE,
        container TEXT, state TEXT, published TEXT)""")

def account():
    uid=os.getenv("IG_USER_ID","")
    if os.getenv("META_OUTBOUND_ENABLED")!="1" or not uid.isdigit():
        raise HTTPException(503,"disabled")
    return uid

def graph(path,fields=None):
    token=os.environ["FB_PAGE_ACCESS_TOKEN"]
    try:
        r=requests.request("GET" if fields is None else "POST",
            "https://graph.facebook.com/v25.0/"+path,
            headers={"Authorization":"Bearer "+token},data=fields,timeout=35,allow_redirects=False)
        data=r.json()
    except Exception:
        raise HTTPException(502,"provider_unavailable") from None
    if not r.ok or "error" in data:
        error=data.get("error",{})
        raise HTTPException(502,{"code":error.get("code"),"subcode":error.get("error_subcode")})
    return data

def auth(header,job):
    _authorize(header)
    if job not in APPROVED:raise HTTPException(403,"unapproved")
    return account()

class Media(BaseModel):
    caption:str=Field(max_length=2200)
    due:int
    kind:str
    content:str=Field(max_length=4000000)

@router.get("/asset/{ticket}")
def asset(ticket:str):
    with connect() as db:
        row=db.execute(f"SELECT media,kind FROM {TABLE} WHERE ticket=%s AND due>%s AND media IS NOT NULL",
                       (ticket,int(time.time())-900)).fetchone()
    if not row:raise HTTPException(404)
    return Response(bytes(row[0]),media_type="video/mp4" if row[1]=="REELS" else "image/jpeg",
                    headers={"Cache-Control":"no-store"})

@router.post("/stage")
def stage(body:Media,authorization:str|None=Header(default=None)):
    import base64
    _authorize(authorization)
    uid=account()
    try:raw=base64.b64decode(body.content,validate=True)
    except ValueError:raise HTTPException(400,"media") from None
    job=hashlib.sha256(f"{uid}|{body.kind}|{body.due}|{body.caption}|".encode()+raw).hexdigest()
    auth(authorization,job)
    if not 0<body.due-time.time()<82800:raise HTTPException(409,"slot")
    ticket=secrets.token_urlsafe(32)
    with connect() as db:
        setup(db)
        row=db.execute(f"""INSERT INTO {TABLE}(job,due,kind,media,ticket,state)
          VALUES(%s,%s,%s,%s,%s,'STAGING') ON CONFLICT DO NOTHING RETURNING job""",
          (job,body.due,body.kind,raw,ticket)).fetchone()
        if not row:return {"job":job,"existing":True}
    fields={"media_type":body.kind}
    if body.kind=="REELS":fields.update(video_url=BASE+"/asset/"+ticket,caption=body.caption,share_to_feed="true")
    else:fields["image_url"]=BASE+"/asset/"+ticket
    try:
        container=graph(uid+"/media",fields)["id"]
        if not str(container).isdigit():raise HTTPException(502,"invalid_container")
    except Exception:
        with connect() as db:
            db.execute(f"DELETE FROM {TABLE} WHERE job=%s AND state='STAGING'",(job,))
        raise
    with connect() as db:
        db.execute(f"UPDATE {TABLE} SET container=%s,state='STAGED' WHERE job=%s",(container,job))
    return {"job":job,"state":"STAGED"}

@router.get("/status/{job}")
def status(job:str,authorization:str|None=Header(default=None)):
    auth(authorization,job)
    with connect() as db:
        setup(db)
        row=db.execute(f"SELECT state,container,published,due FROM {TABLE} WHERE job=%s",(job,)).fetchone()
    if not row:raise HTTPException(404)
    state,container,mid,due=row
    if state=="STAGED":
        state=graph(container+"?fields=status_code").get("status_code")
    return dict(state=state,media_id=mid,due=due)

@router.post("/publish/{job}")
def publish(job:str,authorization:str|None=Header(default=None)):
    uid=auth(authorization,job)
    current=status(job,authorization)
    if current["state"]=="PUBLISHED":return current
    if current["state"]!="FINISHED" or not 0<=time.time()-current["due"]<600:
        raise HTTPException(409,"not_due_or_ready")
    with connect() as db:
        row=db.execute(f"UPDATE {TABLE} SET state='PUBLISHING' WHERE job=%s AND state='STAGED' RETURNING container",(job,)).fetchone()
    if not row:raise HTTPException(409,"already_claimed")
    mid=graph(uid+"/media_publish",{"creation_id":row[0]})["id"]
    with connect() as db:
        db.execute(f"UPDATE {TABLE} SET state='PUBLISHED',published=%s,media=NULL WHERE job=%s",(mid,job))
    return dict(state="PUBLISHED",media_id=mid)
