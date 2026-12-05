"""Link an existing Instagram Story to the actual editorial item (no repost)."""
import json
import os
import re
from datetime import date, datetime, timezone
from contextlib import nullcontext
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

class StorytellingItem(BaseModel):
    media_id: str = Field(pattern=r"^[0-9]+$",max_length=100)
    content_id: str | None = None
    revision: int | None = Field(default=None,ge=0)
    local_time: datetime | None = None
    actual_text: str = Field(default="",max_length=20000)

class AttachStorytelling(BaseModel):
    date: date
    items: list[StorytellingItem] = Field(min_length=1,max_length=100)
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
    linked=db.execute("SELECT 1 FROM marketing_imported_story_v1 WHERE account_id=? AND media_id=?",(account,media_id)).fetchone()
    if not rows and not linked:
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
    rows=db.execute("""SELECT actor_id,comment_text,source_event_at,source_story_url,event_type
        FROM marketing_event_v1 WHERE platform='instagram' AND account_id=?
        AND external_post_id=? AND event_type IN ('message','referral')
        ORDER BY source_event_at DESC LIMIT 200""",(account,media_id)).fetchall()
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    contacts={}
    result=[]
    url=None
    for row in rows:
        actor,text,stamp,raw_url,kind=row
        url=url or safe_story_url(raw_url)
        if actor and actor not in contacts:
            contacts[actor]=None
            if {"crm_identities","crm_contacts"} <= tables:
                ids=db.execute("""SELECT DISTINCT c.id,c.display_name FROM crm_identities i
                    JOIN crm_contacts c ON c.id=i.contact_id
                    WHERE lower(i.platform) LIKE 'instagram%' AND i.external_id=?""",(actor,)).fetchall()
                if len(ids)==1:
                    contacts[actor]=dict(contact_id=ids[0][0],display_name=ids[0][1])
        result.append(dict(actor_id=actor,text=("➕ Перехід за посиланням: "+str(text) if kind=="referral" else text),received_at=stamp,event_type=kind,**(contacts.get(actor) or {})))
    total=db.execute("""SELECT COUNT(*) FROM marketing_event_v1 WHERE platform='instagram'
        AND account_id=? AND external_post_id=? AND event_type IN ('message','referral')""",(account,media_id)).fetchone()[0]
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


def publication_stamp(record,local_time,zone,date_key):
    """Use only the actual Meta timestamp or explicitly confirmed archive time."""
    if record.get("timestamp"):
        try:
            stamp=datetime.fromisoformat(record["timestamp"].replace("Z","+00:00"))
        except (ValueError,TypeError,AttributeError):
            raise HTTPException(422,"Некоректний час публікації Meta.") from None
        if stamp.tzinfo is None:
            raise HTTPException(422,"Meta не підтвердила часовий пояс.")
    elif record.get("provenance")=="verified_story_reply" and local_time and local_time.tzinfo is None:
        from marketing_campaign_schedule_v1 import utc_slot
        stamp=utc_slot(local_time,zone)
    else:
        raise HTTPException(422,"Для архівної Stories вкажіть фактичний час публікації.")
    if stamp.astimezone(ZoneInfo(zone)).date().isoformat()!=date_key or stamp>datetime.now(timezone.utc):
        raise HTTPException(422,"Дата публікації не відповідає даті цієї картки або ще не настала.")
    return stamp.astimezone(timezone.utc)


def attach(db,cid,tid,body,account,record,*,in_batch=False):
    import_schema(db)
    if not body.confirm or not record or record["media_id"]!=body.media_id:
        raise HTTPException(422,"Потрібне підтвердження та перевірений Instagram media ID.")
    with (nullcontext() if in_batch else db):
        if not in_batch:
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
        stamp=publication_stamp(record,body.local_time,c["draft"]["timezone"],t["brief"]["date"]).isoformat()
        rev=t["revision"]+1
        db.execute("INSERT INTO marketing_content_version_v1 VALUES(?,?,?,?)",(tid,rev,body.actual_text.strip(),now()))
        brief=dict(t["brief"])
        from marketing_meta_bridge_v1 import safe_story_url
        brief["imported_story_preview"]={k:v for k,v in {
            "media_url":safe_story_url(record.get("media_url") or record.get("archive_preview_url")),
            "thumbnail_url":safe_story_url(record.get("thumbnail_url")),
            "permalink":instagram_permalink(record.get("permalink")),
            "media_type":record.get("media_type")}.items() if v}
        if record.get("media_type") in ("IMAGE","VIDEO","CAROUSEL_ALBUM"):
            brief["imported_media_type"]=record["media_type"]
        db.execute("UPDATE marketing_content_v1 SET revision=?,status='APPROVED',brief_json=? WHERE id=?",
            (rev,json.dumps(brief,ensure_ascii=False),tid))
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

def attach_storytelling(db,cid,body,account,records):
    """Import an explicitly selected sequence in one transaction, without reposts.
    Additional actual-only frames never change the approved AI plan or planned counts.
    """
    import stories_sales_method_v1 as stories
    import_schema(db)
    if not body.confirm or len({i.media_id for i in body.items})!=len(body.items):
        raise HTTPException(422,"Підтвердьте вибір; кожна Stories має бути у списку лише один раз.")
    targets=[i.content_id for i in body.items if i.content_id]
    if len(set(targets))!=len(targets):
        raise HTTPException(422,"Кожну планову картку можна використати лише один раз.")
    db.commit()
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        draft=c["draft"]
        if (draft.get("sales_algorithm")!=stories.KEY or c["status"] not in IMPORT_STATES
            or c["product_stale"]):
            raise HTTPException(409,"stories_campaign_not_available")
        day=(body.date-date.fromisoformat(draft["start_date"])).days
        if not 0<=day<4:
            raise HTTPException(422,"Дата поза межами кампанії.")
        all_rows=db.execute("SELECT id,plan_revision,item_index,brief_json FROM marketing_content_v1 WHERE campaign_id=?",(cid,)).fetchall()
        same_day=[r for r in all_rows if json.loads(r["brief_json"]).get("date")==body.date.isoformat()]
        if not same_day:
            raise HTTPException(409,"Спочатку створіть завдання з контент-плану на цей день.")
        plan_revision=max(r["plan_revision"] for r in same_day)
        next_index=max(r["item_index"] for r in all_rows if r["plan_revision"]==plan_revision)+1
        next_story=max((int(json.loads(r["brief_json"]).get("story_index") or 0) for r in same_day),default=0)+1
        def order_key(item):
            previous=db.execute("""SELECT p.scheduled_utc FROM marketing_imported_story_v1 i
                JOIN marketing_publication_v1 p ON p.id=i.publication_id
                WHERE i.account_id=? AND i.media_id=?""",(account,item.media_id)).fetchone()
            if previous:
                stamp=datetime.fromisoformat(previous[0].replace("Z","+00:00"))
            else:
                record=records.get(item.media_id)
                if not record or record.get("media_id")!=item.media_id:
                    raise HTTPException(422,"Render не підтвердив Stories "+item.media_id)
                stamp=publication_stamp(record,item.local_time,draft["timezone"],body.date.isoformat())
            return stamp.astimezone(timezone.utc),item.media_id
        result=[]
        for item in sorted(body.items,key=order_key):
            existing=db.execute("""SELECT i.content_id,p.campaign_id,c.brief_json,i.publication_id
                FROM marketing_imported_story_v1 i JOIN marketing_publication_v1 p ON p.id=i.publication_id
                JOIN marketing_content_v1 c ON c.id=i.content_id
                WHERE i.account_id=? AND i.media_id=?""",(account,item.media_id)).fetchone()
            if existing:
                if (existing["campaign_id"]!=cid or json.loads(existing["brief_json"]).get("date")!=body.date.isoformat()
                    or (item.content_id and item.content_id!=existing["content_id"])):
                    raise HTTPException(409,"Stories уже прив’язана до іншої картки, дати або кампанії.")
                result.append(dict(media_id=item.media_id,content_id=existing["content_id"],
                    publication_id=existing["publication_id"],already_linked=True,status="PUBLISHED"))
                continue
            record=records.get(item.media_id)
            if not record or record.get("media_id")!=item.media_id:
                raise HTTPException(422,"Render не підтвердив Stories "+item.media_id)
            if item.content_id:
                task=get(db,cid,item.content_id)
                if (task["brief"].get("date")!=body.date.isoformat()
                    or task["brief"].get("product_id")!=draft["product_ids"][0]
                    or item.revision is None):
                    raise HTTPException(422,"Планова картка не відповідає даті або продукту.")
                tid=item.content_id
                revision=item.revision
            else:
                tid=uuid4().hex
                revision=0
                kind=record.get("media_type")
                brief={"date":body.date.isoformat(),"platform":"instagram","product_id":draft["product_ids"][0],
                    "format":"story","topic":"Опублікована Stories — додатковий кадр","hook":"","cta":"",
                    "campaign_day":day,"stage":stories.DAYS[day]["stage"],"story_index":next_story,
                    "actual_only":True,"imported_media_type":kind}
                db.execute("INSERT INTO marketing_content_v1 VALUES(?,?,?,?,?,?,?)",
                    (tid,cid,plan_revision,next_index,json.dumps(brief,ensure_ascii=False),0,"DRAFT"))
                next_index+=1
                next_story+=1
            linked=attach(db,cid,tid,AttachStory(media_id=item.media_id,revision=revision,
                local_time=item.local_time,actual_text=item.actual_text,confirm=True),account,record,in_batch=True)
            result.append(dict(linked,media_id=item.media_id,content_id=tid))
        return {"items":result,"imported":sum(not r["already_linked"] for r in result),
            "already_linked":sum(r["already_linked"] for r in result),"outbound":False}


class StoryReferralBinding(BaseModel):
    ref: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    expires_on: date


def bind_story_referral(db,cid,account,media,body):
    from marketing_meta_bridge_v1 import referral_schema
    from datetime import timedelta
    import_schema(db)
    referral_schema(db)
    c=read(db,cid)
    if c["draft"].get("sales_algorithm")!="stories_first_sale_4d_v1":
        raise HTTPException(422,"stories_method_required")
    row=db.execute("""SELECT p.scheduled_utc,c.brief_json
        FROM marketing_imported_story_v1 i JOIN marketing_publication_v1 p ON p.id=i.publication_id
        JOIN marketing_content_v1 c ON c.id=p.content_id
        WHERE p.campaign_id=? AND p.status='PUBLISHED' AND i.account_id=? AND i.media_id=?""",(cid,account,media)).fetchone()
    if not row or json.loads(row[1]).get("campaign_day") not in (1,2,3):
        raise HTTPException(422,"Оберіть опубліковану Stories пропозиції дня 1–3.")
    zone=ZoneInfo(c["draft"]["timezone"])
    stamp=datetime.fromisoformat(row[0].replace("Z","+00:00"))
    expires=datetime.combine(body.expires_on+timedelta(days=1),datetime.min.time(),zone).astimezone(timezone.utc)
    if expires<=stamp or expires<=datetime.now(timezone.utc):
        raise HTTPException(422,"Некоректна дата завершення реферальної пропозиції.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT media_id FROM marketing_story_referral_v1 WHERE account_id=? AND ref=?",(account,body.ref)).fetchone()
        other=db.execute("SELECT ref FROM marketing_story_referral_v1 WHERE account_id=? AND media_id=?",(account,media)).fetchone()
        if (old and old[0]!=media) or (other and other[0]!=body.ref):
            raise HTTPException(409,"Цей код або Stories вже має іншу прив’язку.")
        db.execute("""INSERT INTO marketing_story_referral_v1 VALUES(?,?,?,?)
            ON CONFLICT(account_id,ref) DO UPDATE SET expires_utc=excluded.expires_utc""",
            (account,body.ref,media,expires.isoformat()))
        # Recover any signed events received before the operator bound the link.
        db.execute("CREATE TABLE IF NOT EXISTS marketing_meta_referral_cursor_v3 (id INTEGER PRIMARY KEY CHECK(id=1), after_id INTEGER NOT NULL)")
        db.execute("INSERT INTO marketing_meta_referral_cursor_v3 VALUES(1,0) ON CONFLICT(id) DO UPDATE SET after_id=0")
    return {"ref":body.ref,"media_id":media,"expires_utc":expires.isoformat(),"outbound":False}


class ManualStickerImport(BaseModel):
    usernames: list[str] = Field(min_length=1,max_length=100)
    confirm: bool = False


def manual_sticker_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS marketing_manual_sticker_v1 (
        id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, crm_campaign_id TEXT NOT NULL,
        account_id TEXT NOT NULL, media_id TEXT NOT NULL, username TEXT NOT NULL,
        created_at TEXT NOT NULL, UNIQUE(account_id,media_id,username))""")


def manual_sticker_contacts(db,cid,media=None):
    """Operator-confirmed sticker leads, never represented as signed Meta events."""
    manual_sticker_schema(db)
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    result=[]
    sql="SELECT * FROM marketing_manual_sticker_v1 WHERE campaign_id=?"
    params=[cid]
    if media is not None:
        sql+=" AND media_id=?"
        params.append(media)
    for row in db.execute(sql+" ORDER BY created_at,username",params).fetchall():
        item=dict(row)
        ids=[]
        if {"crm_contacts","crm_identities"}<=tables:
            ids=db.execute("""SELECT DISTINCT c.id,c.display_name,i.external_id FROM crm_contacts c
                JOIN crm_identities i ON i.contact_id=c.id
                WHERE lower(i.platform) LIKE 'instagram%'
                AND lower(ltrim(trim(c.display_name),'@'))=?""",(row["username"],)).fetchall()
        verified=[r for r in ids if str(r[2]).isdigit()]
        match=verified[0] if len(ids)==len(verified)==1 else None
        item.update(contact_id=match[0] if match else None,display_name=match[1] if match else None,
                    actor_id=match[2] if match else None,stage="MANUAL_CONTACT_REQUIRED" if match else "IDENTITY_REVIEW_REQUIRED")
        if match and "marketing_funnel_candidate_v1" in tables:
            candidate=db.execute("""SELECT stage FROM marketing_funnel_candidate_v1
                WHERE campaign_id=? AND crm_campaign_id=? AND contact_id=?""",(cid,row["crm_campaign_id"],match[0])).fetchone()
            if candidate and candidate[0]=="REQUEST_READY":
                item["stage"]="REQUEST_READY"
        result.append(item)
    return result


def import_manual_stickers(db,cid,account,media,body):
    from marketing_funnel_bridge_v1 import schema as funnel_schema
    import_schema(db)
    funnel_schema(db)
    manual_sticker_schema(db)
    if not body.confirm:
        raise HTTPException(422,"Підтвердьте, що це саме реакції на наліпку плюсик, не перегляди або лайки.")
    names=sorted({str(u).strip().lstrip("@").lower() for u in body.usernames})
    if any(not re.fullmatch(r"[a-z0-9._]{1,30}",u) for u in names):
        raise HTTPException(422,"Вкажіть точні Instagram usernames без посилань.")
    db.commit()
    with db:
        db.execute("BEGIN IMMEDIATE")
        c=read(db,cid)
        draft=c["draft"]
        if draft.get("sales_algorithm")!="stories_first_sale_4d_v1" or c["status"] not in IMPORT_STATES or c["status"]=="PAUSED" or c["product_stale"]:
            raise HTTPException(409,"stories_campaign_not_available")
        row=db.execute("""SELECT c.brief_json FROM marketing_imported_story_v1 i
            JOIN marketing_publication_v1 p ON p.id=i.publication_id
            JOIN marketing_content_v1 c ON c.id=p.content_id
            WHERE p.campaign_id=? AND p.status='PUBLISHED' AND i.account_id=? AND i.media_id=?""",(cid,account,media)).fetchone()
        if not row or json.loads(row[0]).get("campaign_day") not in (1,2,3):
            raise HTTPException(422,"Оберіть опубліковану Stories пропозиції дня 1–3.")
        target=draft.get("crm_campaign_id")
        if not db.execute("SELECT 1 FROM marketing_funnel_mapping_v1 WHERE campaign_id=? AND crm_campaign_id=? AND product_id=?",
            (cid,target,draft["product_ids"][0])).fetchone():
            raise HTTPException(409,"stories_funnel_mapping_missing")
        added=0
        for username in names:
            added+=db.execute("""INSERT OR IGNORE INTO marketing_manual_sticker_v1
                VALUES(?,?,?,?,?,?,?)""",(uuid4().hex,cid,target,account,media,username,now())).rowcount
        # A sticker click does not open the API messaging window. Never synthesize
        # a Meta event, recipient ID, consent, or send-ready candidate.
        items=manual_sticker_contacts(db,cid,media)
        for item in items:
            if not item["contact_id"]:
                continue
            db.execute("""INSERT INTO marketing_funnel_candidate_v1
                (event_id,campaign_id,crm_campaign_id,contact_id,created_at,stage)
                VALUES(?,?,?,?,?,'MANUAL_CONTACT_REQUIRED')
                ON CONFLICT(campaign_id,crm_campaign_id,contact_id) DO UPDATE SET stage='MANUAL_CONTACT_REQUIRED',event_id=excluded.event_id
                WHERE marketing_funnel_candidate_v1.stage='WAITING_FOR_REQUEST'""",
                ("manual-sticker:"+item["id"],cid,target,item["contact_id"],now()))
        return {"added":added,"items":manual_sticker_contacts(db,cid,media),"outbound":False}


def published_day(db,cid,date_key,account):
    """Return only already-linked publications of the selected campaign day."""
    from marketing_meta_bridge_v1 import safe_story_url,referral_schema
    import_schema(db)
    referral_schema(db)
    read(db,cid)
    rows=db.execute("""SELECT i.media_id,i.content_id,p.scheduled_utc,c.brief_json
        FROM marketing_imported_story_v1 i
        JOIN marketing_publication_v1 p ON p.id=i.publication_id
        JOIN marketing_content_v1 c ON c.id=i.content_id
        WHERE p.campaign_id=? AND i.account_id=? AND p.status='PUBLISHED'
        AND json_extract(c.brief_json,'$.date')=?
        ORDER BY p.scheduled_utc,i.media_id""",(cid,account,date_key)).fetchall()
    # Fetch current media once, not once per publication.
    live,warning=active_stories(account)
    current={x["media_id"]:x for x in live}
    items=[]
    from marketing_funnel_bridge_v1 import schema as funnel_schema
    funnel_schema(db)
    for index,row in enumerate(rows,1):
        media=row["media_id"]
        brief=json.loads(row["brief_json"])
        saved=brief.get("imported_story_preview") or {}
        active=current.get(media,{})
        details=story_details(db,account,media)
        link=db.execute("""SELECT source_story_permalink FROM marketing_event_v1
            WHERE account_id=? AND platform='instagram' AND external_post_id=?
            AND source_story_permalink IS NOT NULL ORDER BY source_event_at DESC LIMIT 1""",(account,media)).fetchone()
        people=details["responders"]
        for person in people:
            stage=db.execute("""SELECT stage FROM marketing_funnel_candidate_v1
                WHERE campaign_id=? AND contact_id=?""",(cid,person["contact_id"])).fetchone() if person["contact_id"] else None
            person["funnel_stage"]=stage[0] if stage else ("NOT_ENROLLED" if person["contact_id"] else "IDENTITY_REVIEW_REQUIRED")
        counts=db.execute("""SELECT COUNT(DISTINCT CASE WHEN trim(comment_text)='🔥' THEN actor_id END),
            COUNT(DISTINCT actor_id) FROM marketing_event_v1
            WHERE platform='instagram' AND account_id=? AND external_post_id=? AND event_type IN ('message','referral')""",(account,media)).fetchone()
        binding=db.execute("SELECT ref,expires_utc FROM marketing_story_referral_v1 WHERE account_id=? AND media_id=?",(account,media)).fetchone()
        items.append(dict(media_id=media,content_id=row["content_id"],published_at=row["scheduled_utc"],
            referral=dict(binding) if binding else None,campaign_day=brief.get("campaign_day"),
            manual_stickers=manual_sticker_contacts(db,cid,media),
            index=index,media_type=active.get("media_type") or saved.get("media_type") or brief.get("imported_media_type"),
            media_url=safe_story_url(active.get("media_url")) or safe_story_url(saved.get("media_url")) or details["preview_url"],
            thumbnail_url=safe_story_url(active.get("thumbnail_url")) or safe_story_url(saved.get("thumbnail_url")),
            permalink=instagram_permalink(active.get("permalink")) or instagram_permalink(saved.get("permalink")) or instagram_permalink(link[0] if link else None),
            fire_count=counts[0],people_count=counts[1],total_replies=details["total_replies"],
            responders=people,truncated=details["truncated"]))
    return {"items":items,"warning":warning,"date":date_key}


def register(router,auth,connect):
    @router.post("/marketing/v1/campaigns/{cid}/existing-stories/{media_id}/manual-stickers",dependencies=[Depends(auth)])
    def manual_stickers(cid:str,media_id:str,body:ManualStickerImport):
        db=connect()
        try: return import_manual_stickers(db,cid,account_config(),media_id,body)
        finally: db.close()

    @router.put("/marketing/v1/campaigns/{cid}/existing-stories/{media_id}/referral",dependencies=[Depends(auth)])
    def bind_referral(cid:str,media_id:str,body:StoryReferralBinding):
        db=connect()
        try: return bind_story_referral(db,cid,account_config(),media_id,body)
        finally: db.close()

    @router.get("/marketing/v1/campaigns/{cid}/published-storytelling",dependencies=[Depends(auth)])
    def published(cid:str,day:date):
        db=connect()
        try:
            return published_day(db,cid,day.isoformat(),account_config())
        finally: db.close()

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

    @router.post("/marketing/v1/campaigns/{cid}/existing-stories/attach-day",dependencies=[Depends(auth)])
    def attach_day(cid:str,body:AttachStorytelling):
        db=connect()
        try:
            account=account_config()
            records={x["media_id"]:x for x in candidates(db,account)["items"]}
            result=attach_storytelling(db,cid,body,account,records)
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
