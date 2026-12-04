"""Link an existing Instagram Story to the actual editorial item (no repost)."""
import json
import os
import re
from datetime import datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from marketing_campaign_core_v1 import read, now
from marketing_campaign_content_v1 import get
from marketing_campaign_events_v1 import schema, reconcile_unmatched
STORY_FORMATS={"story","stories","сторіс"}
IMPORT_STATES={"PLAN_READY","REVIEW_REQUIRED","READY","SCHEDULED","ACTIVE","PAUSED"}

class AttachStory(BaseModel):
    media_id: str = Field(pattern=r"^[0-9]+$",max_length=100)
    revision: int = Field(ge=0)
    local_time: datetime | None = None
    actual_text: str = Field(default="",max_length=20000)
    confirm: bool = False

def import_schema(db):
    schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_imported_story_v1 (
        publication_id TEXT PRIMARY KEY, content_id TEXT NOT NULL UNIQUE,
        account_id TEXT NOT NULL, media_id TEXT NOT NULL,
        provenance TEXT NOT NULL, imported_at TEXT NOT NULL,
        UNIQUE(account_id,media_id))""")

def account_config():
    account=os.getenv("IG_USER_ID","").strip()
    if not re.fullmatch(r"[0-9]+",account):
        raise HTTPException(503,"Instagram акаунт не налаштований.")
    return account


def instagram_permalink(value):
    from urllib.parse import urlsplit
    if not isinstance(value,str):
        return None
    try:
        p=urlsplit(value)
        if (p.scheme=="https" and p.hostname in ("instagram.com","www.instagram.com")
            and not p.username and not p.password and p.port in (None,443)
            and re.fullmatch(r"/stories/[A-Za-z0-9._]+/[0-9]+/?",p.path)):
            return p._replace(query="",fragment="").geturl()
    except ValueError:
        pass
    return None


def resolve_story(db,account,media_id):
    from marketing_meta_bridge_v1 import gateway_get, safe_story_url
    import_schema(db)
    rows=db.execute("""SELECT event_key FROM marketing_event_v1 WHERE platform='instagram'
        AND account_id=? AND external_post_id=? AND event_type='message'
        ORDER BY source_event_at DESC LIMIT 3""",(account,media_id)).fetchall()
    mid=next((r[0][8:] for r in rows if r[0].startswith("message:") and re.fullmatch(r"[A-Za-z0-9_:.=+-]{1,512}",r[0][8:])), "")
    if not rows:
        live,_=active_stories(account)
        if not any(x["media_id"]==media_id for x in live):
            raise HTTPException(404,"Stories не знайдено для цього акаунта.")
    try:
        data=gateway_get("/api/meta-queue/instagram-story-detail",{"media_id":media_id,"message_id":mid})
    except HTTPException as exc:
        return {"ok":False,"reason":str(exc.detail)}
    if not data.get("ok"):
        return {"ok":False,"reason":data.get("reason","STORY_MEDIA_UNAVAILABLE")}
    if str(data.get("account_id"))!=account or str(data.get("media_id"))!=media_id:
        return {"ok":False,"reason":"STORY_ID_MISMATCH"}
    return {"ok":True,"media_id":media_id,"media_type":data.get("media_type"),
        "media_url":safe_story_url(data.get("media_url")),
        "thumbnail_url":safe_story_url(data.get("thumbnail_url")),
        "permalink":instagram_permalink(data.get("permalink")),
        "timestamp":data.get("timestamp"),"original_text":data.get("caption")}


def active_stories(account):
    from marketing_meta_bridge_v1 import gateway_get
    try:
        payload = gateway_get("/api/meta-queue/instagram-stories")
    except HTTPException as exc:
        return [], str(exc.detail) + " · архів вебхуків доступний окремо."
    if not payload.get("ok"):
        return [], "Render не отримав активні Stories: " + str(payload.get("reason","META_API_ERROR")) + " / " + str(payload.get("code",""))
    if str(payload.get("account_id")) != account:
        return [], "Instagram акаунти Mac і Render не збігаються."
    rows=[]
    for item in payload.get("data",[]):
        ident=str(item.get("id",""))
        if not ident.isdigit() or not item.get("timestamp"):
            continue
        rows.append({"media_id":ident,"timestamp":item["timestamp"],
                     "media_type":item.get("media_type"),"media_url":item.get("media_url"),
                     "thumbnail_url":item.get("thumbnail_url"),"permalink":instagram_permalink(item.get("permalink")),
                     "original_text":item.get("caption"),
                     "provenance":"instagram_active_story"})
    return rows,None

def candidates(db,account):
    import_schema(db)
    live,warning=active_stories(account)
    ids={x["media_id"] for x in live}
    # These messages were already verified by the signed Meta replay adapter.
    # An inbound timestamp is not the time of publication.
    historical=db.execute("""SELECT external_post_id,COUNT(*) AS event_count,
        COUNT(DISTINCT CASE WHEN trim(comment_text)='🔥' THEN actor_id END) AS fire_count,
        MIN(source_event_at) AS first_reply_at,MAX(source_event_at) AS last_reply_at
        FROM marketing_event_v1 WHERE platform='instagram' AND account_id=?
        AND event_type='message' AND length(external_post_id)>0
        GROUP BY external_post_id ORDER BY MAX(source_event_at) DESC""",(account,)).fetchall()
    for media,count,fire_count,first,last in historical:
        if not str(media).isdigit():
            continue
        details={"event_count":count,"fire_count":fire_count,"first_reply_at":first,"last_reply_at":last}
        if media not in ids:
            live.append(dict(media_id=media,timestamp=None,provenance="verified_story_reply",**details))
        else:
            next(x for x in live if x["media_id"]==media).update(details)
    from marketing_meta_bridge_v1 import safe_story_url
    for item in live:
        if not item.get("media_url"):
            urls=db.execute("""SELECT source_story_url FROM marketing_event_v1
                WHERE platform='instagram' AND account_id=? AND external_post_id=?
                AND source_story_url IS NOT NULL ORDER BY source_event_at DESC LIMIT 20""",
                (account,item["media_id"])).fetchall()
            item["archive_preview_url"]=next((url for row in urls if (url:=safe_story_url(row[0]))),None)
        if not item.get("permalink"):
            links=db.execute("""SELECT source_story_permalink FROM marketing_event_v1
                WHERE platform='instagram' AND account_id=? AND external_post_id=?
                AND source_story_permalink IS NOT NULL ORDER BY source_event_at DESC LIMIT 20""",
                (account,item["media_id"])).fetchall()
            item["permalink"]=next((url for row in links if (url:=instagram_permalink(row[0]))),None)
        item["already_linked"]=bool(db.execute("""SELECT 1 FROM marketing_publication_attempt_v1
            WHERE account_id=? AND external_id=? AND finished_at IS NOT NULL""",(account,item["media_id"])).fetchone())
    return {"account_id":account,"items":live,"warning":warning}

def story_details(db, account, media_id):
    """Local authorized view of archived replies, not the original Story caption."""
    from marketing_meta_bridge_v1 import safe_story_url
    import_schema(db)
    rows=db.execute("""SELECT actor_id,comment_text,source_event_at,source_story_url
        FROM marketing_event_v1 WHERE platform='instagram' AND account_id=?
        AND external_post_id=? AND event_type='message'
        ORDER BY source_event_at DESC LIMIT 200""",(account,media_id)).fetchall()
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    contacts={}
    result=[]
    url=None
    for row in rows:
        actor,text,stamp,raw_url=row
        url=url or safe_story_url(raw_url)
        if actor and actor not in contacts:
            contacts[actor]=None
            if {"crm_identities","crm_contacts"} <= tables:
                ids=db.execute("""SELECT DISTINCT c.id,c.display_name FROM crm_identities i
                    JOIN crm_contacts c ON c.id=i.contact_id
                    WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(actor,)).fetchall()
                if len(ids)==1:
                    contacts[actor]=dict(contact_id=ids[0][0],display_name=ids[0][1])
        result.append(dict(actor_id=actor,text=text,received_at=stamp,**(contacts.get(actor) or {})))
    total=db.execute("""SELECT COUNT(*) FROM marketing_event_v1 WHERE platform='instagram'
        AND account_id=? AND external_post_id=? AND event_type='message'""",(account,media_id)).fetchone()[0]
    grouped={}
    for reply in result:
        actor=reply["actor_id"]
        if not actor:
            continue
        group=grouped.setdefault(actor,{"actor_id":actor,"display_name":reply.get("display_name"),
            "contact_id":reply.get("contact_id"),"fire_count":0,"replies":[]})
        group["replies"].append({"text":reply["text"],"received_at":reply["received_at"]})
        if (reply["text"] or "").strip()=="🔥":
            group["fire_count"]+=1
    return {"media_id":media_id,"preview_url":url,"replies":result,"total_replies":total,
            "responders":list(grouped.values()),"original_text":None,"truncated":total>len(result)}


def attach(db,cid,tid,body,account,record):
    import_schema(db)
    if not body.confirm or not record or record["media_id"]!=body.media_id:
        raise HTTPException(422,"Потрібне підтвердження та перевірений Instagram media ID.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        t=get(db,cid,tid)
        if t["brief"].get("platform")!="instagram" or str(t["brief"].get("format","")).strip().casefold() not in STORY_FORMATS:
            raise HTTPException(422,"Імпорт призначено для карток Instagram Stories.")
        existing=db.execute("SELECT publication_id,account_id,media_id FROM marketing_imported_story_v1 WHERE content_id=?",(tid,)).fetchone()
        if existing:
            if tuple(existing[1:])!=(account,body.media_id):
                raise HTTPException(409,"Іншу Stories вже прив’язано.")
            return {"publication_id":existing[0],"status":"PUBLISHED","already_linked":True}
        if c["product_stale"] or c["status"] not in IMPORT_STATES or t["revision"]!=body.revision:
            raise HTTPException(409,"revision_state_or_product_conflict")
        if db.execute("""SELECT 1 FROM marketing_publication_attempt_v1 WHERE account_id=? AND external_id=?""",(account,body.media_id)).fetchone():
            raise HTTPException(409,"Ця Stories вже належить публікації.")
        prior=db.execute("SELECT id,status,content_revision FROM marketing_publication_v1 WHERE content_id=?",(tid,)).fetchall()
        if prior and (len(prior)!=1 or prior[0]["status"]!="SCHEDULED" or prior[0]["content_revision"]!=t["revision"] or db.execute("SELECT 1 FROM marketing_publication_attempt_v1 WHERE publication_id=?",(prior[0]["id"],)).fetchone()):
            raise HTTPException(409,"Ця картка вже опублікована або передана воркеру. Повторна прив’язка неможлива.")
        zone=ZoneInfo(c["draft"]["timezone"])
        if record.get("timestamp"):
            stamp=datetime.fromisoformat(record["timestamp"].replace("Z","+00:00"))
            if stamp.tzinfo is None:
                raise HTTPException(422,"Meta не підтвердила часовий пояс.")
        elif record["provenance"]=="verified_story_reply" and body.local_time and body.local_time.tzinfo is None:
            from marketing_campaign_schedule_v1 import utc_slot
            stamp=utc_slot(body.local_time,c["draft"]["timezone"])
        else:
            raise HTTPException(422,"Для архівної Stories вкажіть фактичний час публікації.")
        if stamp.astimezone(zone).date().isoformat()!=t["brief"]["date"] or stamp>datetime.now(timezone.utc):
            raise HTTPException(422,"Дата публікації не відповідає даті цієї картки або ще не настала.")
        stamp=stamp.astimezone(timezone.utc).isoformat()
        rev=t["revision"]+1
        db.execute("INSERT INTO marketing_content_version_v1 VALUES(?,?,?,?)",(tid,rev,body.actual_text.strip(),now()))
        db.execute("UPDATE marketing_content_v1 SET revision=?,status='APPROVED' WHERE id=?",(rev,tid))
        if prior:
            pid=prior[0]["id"]
            db.execute("UPDATE marketing_publication_v1 SET content_revision=?,scheduled_utc=?,status='PUBLISHED' WHERE id=? AND status='SCHEDULED'",(rev,stamp,pid))
        else:
            pid=uuid4().hex
            db.execute("INSERT INTO marketing_publication_v1 VALUES(?,?,?,?,?,?,?,?)",(pid,cid,tid,rev,"instagram",stamp,"PUBLISHED",now()))
        # This is an imported confirmation, not an outbound worker claim.
        db.execute("""INSERT INTO marketing_publication_attempt_v1
            (publication_id,token,claimed_at,lease_until,external_id,finished_at,account_id)
            VALUES(?,?,?,?,?,?,?)""",(pid,"import-"+uuid4().hex,stamp,stamp,body.media_id,stamp,account))
        db.execute("INSERT INTO marketing_imported_story_v1 VALUES(?,?,?,?,?,?)",(pid,tid,account,body.media_id,record["provenance"],now()))
        remaining=db.execute("SELECT COUNT(*) FROM marketing_content_v1 WHERE campaign_id=? AND status!='APPROVED'",(cid,)).fetchone()[0]
        db.execute("UPDATE marketing_campaign_v1 SET status=?,revision=revision+1,updated_at=? WHERE id=?",
            (c["status"] if c["status"] in ("SCHEDULED","ACTIVE","PAUSED") else ("REVIEW_REQUIRED" if remaining else "READY"),now(),cid))
        return {"publication_id":pid,"status":"PUBLISHED","already_linked":False}

def register(router,auth,connect):
    @router.get("/marketing/v1/campaigns/{cid}/existing-stories",dependencies=[Depends(auth)])
    def listing(cid:str):
        db=connect()
        try:
            c=read(db,cid)
            if "instagram" not in c["draft"].get("platforms",[]):
                raise HTTPException(422,"Кампанія не містить Instagram.")
            account=account_config()
            return candidates(db,account)
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/existing-stories/{media_id}/resolve",dependencies=[Depends(auth)])
    def resolve(cid:str,media_id:str):
        if not re.fullmatch(r"[0-9]{1,100}",media_id):
            raise HTTPException(422,"Некоректний media ID.")
        db=connect()
        try:
            if "instagram" not in read(db,cid)["draft"].get("platforms",[]):
                raise HTTPException(422,"Кампанія не містить Instagram.")
            return resolve_story(db,account_config(),media_id)
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/existing-stories/{media_id}/details",dependencies=[Depends(auth)])
    def details(cid:str,media_id:str):
        if not re.fullmatch(r"[0-9]{1,100}",media_id):
            raise HTTPException(422,"Некоректний media ID.")
        db=connect()
        try:
            if "instagram" not in read(db,cid)["draft"].get("platforms",[]):
                raise HTTPException(422,"Кампанія не містить Instagram.")
            return story_details(db,account_config(),media_id)
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/existing-stories/sync",dependencies=[Depends(auth)])
    def sync_archive(cid:str):
        from marketing_meta_bridge_v1 import replay
        db=connect()
        try:
            if "instagram" not in read(db,cid)["draft"].get("platforms",[]):
                raise HTTPException(422,"Кампанія не містить Instagram.")
            result=replay(db,manual=True)
            result["reconciled_events"]=reconcile_unmatched(db)
            from marketing_funnel_bridge_v1 import enroll_interest
            result["interest"]=enroll_interest(db,cid)
            return result
        finally: db.close()

    @router.post("/marketing/v1/campaigns/{cid}/content/{tid}/attach-existing-story",dependencies=[Depends(auth)])
    def link(cid:str,tid:str,body:AttachStory):
        db=connect()
        try:
            account=account_config()
            items=candidates(db,account)["items"]
            row=next((x for x in items if x["media_id"]==body.media_id),None)
            result=attach(db,cid,tid,body,account,row)
            result["reconciled_events"]=reconcile_unmatched(db)
            from marketing_funnel_bridge_v1 import enroll_interest
            result["interest"]=enroll_interest(db,cid)
            result["outbound"]=False
            return result
        finally: db.close()
