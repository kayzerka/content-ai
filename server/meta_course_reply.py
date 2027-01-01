"""One reply per approved course stage, scoped to a verified two-way dialog."""
import hashlib
import os
import re
import time

import requests
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from meta_outbound_render_v1 import _authorize
from meta_event_queue_v1 import connect

router = APIRouter(prefix="/api/course-reply")
INVITE = "0528f4e4c5028266296a7a54ed24d60e4367c614e71c2475fb5ea124c9594724"
PROGRAM = "f80633a2ce92a732ad9b33a97c7c6122ed7da08ee247ef404cffa674aaafa88e"
ACCESS = "Оплату отримано. Відкрийте бота й натисніть Start."
TABLE = "meta_private.course_button_delivery"

def digest(text):
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()

class Reply(BaseModel):
    recipient: str = Field(pattern=r"^[0-9]{5,32}$")
    invite: str = Field(min_length=8,max_length=512)
    reply_ms: int
    program: str = Field(min_length=1,max_length=640)
    url: str = Field(min_length=10,max_length=300)
    stage: str = Field(pattern=r"^(offer|access)$")

def template(body):
    if body.stage=="offer":
        valid=(digest(body.program)==PROGRAM and
               re.fullmatch(r"https://secure[.]wayforpay[.]com/invoice/[A-Za-z0-9_-]+",body.url))
        label="Оплатити 999 грн"
    else:
        valid=(body.program==ACCESS and re.fullmatch(
            r"https://t[.]me/DashaKarmologRegresologBV_bot[?]start=crm_[A-Za-z0-9_-]{32}",body.url))
        label="Розпочати навчання"
    if not valid or len(body.program.encode('utf-16-le'))>1280:
        raise HTTPException(422,"unapproved_template")
    return {"messaging_type":"RESPONSE","recipient":{"id":body.recipient},
            "message":{"attachment":{"type":"template","payload":{"template_type":"button",
            "text":body.program,"buttons":[{"type":"web_url","title":label,"url":body.url}]}}}}

def evidence(rows,body,account,now):
    start=reply=latest=other=0
    for (payload,) in rows:
        if payload.get("object")!="instagram":continue
        for entry in payload.get("entry",[]):
            if str(entry.get("id"))!=account:continue
            for event in entry.get("messaging",[]):
                m=event.get("message") or {}
                ts=event.get("timestamp")
                if not m.get("mid") or not isinstance(ts,int) or ts>now:continue
                pair=tuple(str((event.get(k) or {}).get("id")) for k in ("sender","recipient"))
                text=m.get("text") or ""
                if pair==(account,body.recipient) and m.get("is_echo"):
                    if m["mid"]==body.invite and not m.get("is_deleted") and digest(text)==INVITE:
                        start=ts
                    else:other=max(other,ts)
                if pair==(body.recipient,account) and not m.get("is_echo"):
                    if m.get("is_deleted") or "👎" in text or "🙅" in text:
                        latest=max(latest,ts)
                        if ts==body.reply_ms:raise HTTPException(409,"withdrawn")
                    elif re.search(r"\w",text):
                        latest=max(latest,ts)
                        if ts==body.reply_ms:reply=ts
    if not (0<start<reply and 0<=now-reply<86400000):
        raise HTTPException(403,"dialog_not_verified")
    return body.stage=="access" or (latest==reply and other<start)

def settings(header):
    _authorize(header)
    account=os.getenv("IG_USER_ID","")
    page=os.getenv("FB_PAGE_ID","")
    token=os.getenv("FB_PAGE_ACCESS_TOKEN","")
    if os.getenv("META_OUTBOUND_ENABLED")!="1" or not account.isdigit() or not page.isdigit() or not token:
        raise HTTPException(503,"transport_disabled")
    return account,page,token

def check(db,body,account):
    rows=db.execute("""SELECT payload FROM meta_private.meta_webhook_events
        WHERE received_at>NOW()-interval '48 hours' AND payload->>'object'='instagram'
        AND strpos(payload::text,%s)>0 ORDER BY id""",(body.recipient,))
    return evidence(rows,body,account,int(time.time()*1000))

@router.post("/preview")
def preview(body:Reply,authorization:str|None=Header(default=None)):
    account,page,token=settings(authorization)
    payload=template(body)
    with connect() as db:
        eligible=check(db,body,account)
    return dict(verified=True,eligible=eligible,button=payload["message"]["attachment"]["payload"]["buttons"][0]["title"])

@router.post("/send")
def send(body:Reply,authorization:str|None=Header(default=None)):
    account,page,token=settings(authorization)
    payload=template(body)
    key=hashlib.sha256((account+"|"+body.recipient+"|"+body.invite).encode()).hexdigest()
    url_hash=hashlib.sha256(body.url.encode()).hexdigest()
    with connect() as db:
        db.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE}(
            dialog TEXT,stage TEXT,url_hash TEXT UNIQUE NOT NULL,state TEXT NOT NULL,mid TEXT,
            created TIMESTAMPTZ DEFAULT NOW(),PRIMARY KEY(dialog,stage))""")
        prior=db.execute(f"SELECT state,mid,url_hash FROM {TABLE} WHERE dialog=%s AND stage=%s",
                         (key,body.stage)).fetchone()
        if prior:
            if prior[2]!=url_hash:raise HTTPException(409,"already_claimed")
            return dict(state=prior[0],mid=prior[1],duplicate=True)
        if not check(db,body,account):raise HTTPException(409,"dialog_changed")
        if body.stage=="access" and not db.execute(f"SELECT 1 FROM {TABLE} WHERE dialog=%s AND stage='offer' AND state='accepted'",(key,)).fetchone():
            raise HTTPException(409,"manual_handoff")
        if not db.execute(f"""INSERT INTO {TABLE}(dialog,stage,url_hash,state) VALUES(%s,%s,%s,'pending')
            ON CONFLICT DO NOTHING RETURNING dialog""",(key,body.stage,url_hash)).fetchone():
            raise HTTPException(409,"already_claimed")
    state,mid,code="unknown",None,None
    try:
        res=requests.post(f"https://graph.facebook.com/v25.0/{page}/messages",json=payload,
            headers={"Authorization":"Bearer "+token},timeout=25,allow_redirects=False)
        data=res.json()
        if res.ok and data.get("message_id") and str(data.get("recipient_id"))==body.recipient:
            state,mid="accepted",data["message_id"]
        elif data.get("error"):
            state,code="rejected",data["error"].get("code")
    except (requests.RequestException,ValueError):
        pass
    with connect() as db:
        db.execute(f"UPDATE {TABLE} SET state=%s,mid=%s WHERE dialog=%s AND stage=%s",
                   (state,mid,key,body.stage))
    return dict(state=state,mid=mid,code=code)
