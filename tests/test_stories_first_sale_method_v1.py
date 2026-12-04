"""Regression tests for the approved Stories method and existing publication bridge."""
import json
import sqlite3
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from types import SimpleNamespace
import pytest
from fastapi import HTTPException, FastAPI
from fastapi.testclient import TestClient

SERVER=Path(__file__).resolve().parents[1]/"server"
sys.path.insert(0,str(SERVER))
import stories_sales_method_v1 as method
import marketing_campaign_core_v1 as core
import marketing_story_import_v1 as importer
import marketing_campaign_content_v1 as content
import marketing_campaign_schedule_v1 as schedule
from marketing_campaign_events_v1 import ingest_verified, reconcile_unmatched

ZONE=ZoneInfo("Europe/Berlin")

def test_method_only_day_zero_has_fixed_count():
    m=method.method()
    assert [d["day"] for d in m["days"]]==[0,1,2,3]
    assert [d["stage"] for d in m["days"]]==["intrigue","offer","objections","close"]
    assert m["days"][0]["cta"]=="🔥" and m["days"][1]["cta"]=="+"
    method.validate_selection("first_sale",method.KEY,"instagram")
    with pytest.raises(HTTPException):
        method.validate_selection("upsell",method.KEY,"instagram")
    with pytest.raises(HTTPException):
        method.validate_selection("first_sale",method.KEY,"telegram")

def test_graph_waits_for_request_and_consent_and_no_invented_timers():
    from crm_campaign_graph_engine_v1 import compile_graph,transition
    graph=method.direct_graph(dict(opening="Запит?",offer="Підходить формат?",question="Уточню питання.",payment="Узгодимо умови."))
    compiled=compile_graph(graph)
    assert all(n["delay_seconds"]==0 and n["response_timeout_seconds"]==0 for n in graph["nodes"])
    assert transition(compiled,"campaign_1","timer")["status"]=="waiting_for_verified_inbound"
    assert transition(compiled,"campaign_5","operator_classification",approved=True,branch_label="згода")["next_node"]=="campaign_7"
    assert transition(compiled,"campaign_5","operator_classification",approved=True,branch_label="відмова")["next_node"]=="campaign_8"
    assert transition(compiled,"campaign_5","operator_classification",approved=True,branch_label="невідомо")["next_node"] is None
    with pytest.raises(HTTPException):method.direct_graph({"opening":"missing other stages"})

@pytest.fixture
def store(tmp_path,monkeypatch,request):
    file=tmp_path/"crm.sqlite"
    def connect():
        db=sqlite3.connect(file);db.row_factory=sqlite3.Row;return db
    monkeypatch.setattr(core,"load_product_knowledge",lambda db,pid:{"id":pid,"name":"Хорар — 3 питання"})
    start=datetime.now(ZONE).date()-timedelta(days=getattr(request,'param',0))
    draft=core.Draft(title="Хорар",product_ids=["p"],audience="Аудиторія",goal="Покупка",
                     start_date=start,days=4,platforms=["instagram"],sales_algorithm=method.KEY,
                     crm_campaign_id="crm",story_counts=[1,2,4,3])
    db=connect()
    db.execute("CREATE TABLE crm_products(id TEXT PRIMARY KEY,active INTEGER)")
    db.execute("INSERT INTO crm_products VALUES('p',1)")
    db.execute("""CREATE TABLE crm_marketing_campaign_drafts_v3(id TEXT PRIMARY KEY,title TEXT,product_id TEXT,
       scenario TEXT,channel TEXT,blocks_json TEXT,report_json TEXT)""")
    db.execute("INSERT INTO crm_marketing_campaign_drafts_v3 VALUES(?,?,?,?,?,?,?)",
               ("crm","Хорар","p","first_sale","instagram","[]",
                json.dumps({"sales_algorithm":method.KEY,"sales_offer":"Грошовий кармічний розбір на 2027 рік — відеопрезентація"})))
    importer.import_schema(db)
    db.execute("INSERT INTO marketing_campaign_v1 VALUES(?,?,?,?,?,?)",
               ("mp",draft.model_dump_json(),core.digest(core.facts(db,draft)),"PLAN_READY",1,core.now()))
    core._bind_sales(db,"mp",draft)
    rows=[]
    for day,count in enumerate(draft.story_counts):
        for i in range(count):
            rows.append(dict(date=(start+timedelta(days=day)).isoformat(),platform="instagram",product_id="p",format="story",topic="тема",hook="хук",cta="CTA"))
    plan=method.annotate_plan(rows,draft)
    for i,brief in enumerate(plan):
        db.execute("INSERT INTO marketing_content_v1 VALUES(?,?,?,?,?,?,?)",
                   (f"t{i}","mp",1,i,json.dumps(brief),0,"DRAFT"))
    db.commit();db.close()
    return connect,draft,plan

def test_link_counts_and_scope(store):
    connect,draft,plan=store
    with connect() as db:
        b=method.bound_campaign(db,draft)
        assert b["id"]=="crm" and "2027" in b["offer"]
        assert db.execute("SELECT crm_campaign_id FROM marketing_funnel_mapping_v1 WHERE campaign_id='mp'").fetchone()[0]=="crm"
        assert [sum(x["campaign_day"]==i for x in plan) for i in range(4)]==[1,2,4,3]
        with pytest.raises(HTTPException):
            method.annotate_plan(plan[:-1],draft)
        with pytest.raises(HTTPException):
            method.bound_campaign(db,draft.model_copy(update={"story_counts":[2,2,4,3]}))
        with pytest.raises(HTTPException):
            method.bound_campaign(db,draft.model_copy(update={"product_ids":["other"]}))

def test_import_day_zero_reconciles_verified_reactions_and_is_idempotent(store):
    connect,draft,plan=store
    with connect() as db:
        event=dict(platform="instagram",account_id="123",event_key="message:1",external_post_id="456",
                   event_type="message",actor_id="789",comment_text="🔥")
        assert ingest_verified(db,**event)["status"]=="UNMATCHED"
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE).isoformat()
        record={"media_id":"456","timestamp":stamp,"provenance":"instagram_active_story"}
        body=importer.AttachStory(media_id="456",revision=0,actual_text="Вже опублікована інтрига",confirm=True)
        result=importer.attach(db,"mp","t0",body,"123",record)
        assert result["status"]=="PUBLISHED" and reconcile_unmatched(db)==1
        assert reconcile_unmatched(db)==0
        assert importer.attach(db,"mp","t0",body,"123",record)["already_linked"]
        assert db.execute("SELECT COUNT(*) FROM marketing_publication_v1").fetchone()[0]==1
        assert content.get(db,"mp","t0")["existing_story"]["media_id"]=="456"
        assert method.task_locked(db,"t0")
        assert method.prior_events(db,"mp",(draft.start_date+timedelta(days=1)).isoformat())[0]["message"]=="🔥"
        assert ingest_verified(db,**event)["status"]=="ATTRIBUTED_REVIEW_REQUIRED"
        assert db.execute("SELECT COUNT(*) FROM marketing_event_v1").fetchone()[0]==1

def test_import_requires_real_story_date_and_confirmation(store):
    connect,draft,_=store
    with connect() as db:
        body=importer.AttachStory(media_id="456",revision=0,confirm=True)
        with pytest.raises(HTTPException):
            importer.attach(db,"mp","t0",body,"123",None)
        with pytest.raises(HTTPException):
            importer.attach(db,"mp","t1",body,"123",{"media_id":"456","provenance":"verified_story_reply"})
        with pytest.raises(HTTPException):
            importer.attach(db,"mp","t0",body,"123",{"media_id":"456","provenance":"verified_story_reply"})
        assert db.execute("SELECT COUNT(*) FROM marketing_publication_v1").fetchone()[0]==0

def test_schedule_later_days_without_reposting_import(store):
    connect,draft,_=store
    with connect() as db:
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE).isoformat()
        importer.attach(db,"mp","t0",importer.AttachStory(media_id="456",revision=0,confirm=True),"123",
                        {"media_id":"456","timestamp":stamp,"provenance":"instagram_active_story"})
        for tid in ("t1","t2"):
            db.execute("UPDATE marketing_content_v1 SET revision=1,status='APPROVED' WHERE id=?",(tid,))
            db.execute("INSERT INTO marketing_content_version_v1 VALUES(?,?,?,?)",(tid,1,"Погоджено",core.now()))
        rev=core.read(db,"mp")["revision"]
    app=FastAPI();schedule.register(app,lambda:True,connect)
    client=TestClient(app)
    url="/marketing/v1/campaigns/mp/schedule"
    day=(draft.start_date+timedelta(days=1)).isoformat()
    slots=[dict(content_id=t,content_revision=1,local_time=day+"T12:00:00") for t in ("t1","t2")]
    assert client.post(url,json={"revision":rev,"slots":slots[:1]}).status_code==422
    response=client.post(url,json={"revision":rev,"slots":slots})
    assert response.status_code==200,response.text
    rows=response.json()["publications"]
    assert sum(x["status"]=="PUBLISHED" for x in rows)==1
    assert sum(x["status"]=="SCHEDULED" for x in rows)==2
    assert method.rolling(response.json()["campaign"])
    assert client.post(url,json={"revision":response.json()["campaign"]["revision"],"slots":slots}).status_code==422

@pytest.mark.parametrize("event_type,day,text,expected",[
    ("message",0,"🔥","interest"),("message",1,"+","request"),("message",2,"Яка ціна?","review_question"),
    ("view",1,"+","ignore"),("aggregate",3,"+","ignore"),("like",3,None,"reminder_review")])
def test_story_reaction_roles(event_type,day,text,expected):
    assert method.story_reaction_role({"campaign_day":day},event_type,text)==expected


@pytest.mark.parametrize("store",[1,2,3],indirect=True)
def test_import_any_day_and_replace_unclaimed_schedule(store):
    connect,draft,plan=store
    with connect() as db:
        today=datetime.now(ZONE).date()
        index=next(i for i,brief in enumerate(plan) if brief["date"]==today.isoformat())
        tid=f"t{index}"
        stamp=datetime.combine(today,datetime.min.time(),ZONE).isoformat()
        db.execute("UPDATE marketing_content_v1 SET revision=1,status='APPROVED' WHERE id=?",(tid,))
        db.execute("INSERT INTO marketing_content_version_v1 VALUES(?,1,'approved',?)",(tid,core.now()))
        db.execute("UPDATE marketing_campaign_v1 SET status='ACTIVE' WHERE id='mp'")
        db.execute("INSERT INTO marketing_publication_v1 VALUES('slot','mp',?,1,'instagram',?,'SCHEDULED',?)",(tid,stamp,core.now()))
        db.commit()
        body=importer.AttachStory(media_id="999",revision=1,confirm=True)
        record={"media_id":"999","timestamp":stamp,"provenance":"instagram_active_story"}
        result=importer.attach(db,"mp",tid,body,"123",record)
        assert result["publication_id"]=="slot"
        assert core.read(db,"mp")["status"]=="ACTIVE"
        assert db.execute("SELECT COUNT(*) FROM marketing_publication_v1 WHERE content_id=?",(tid,)).fetchone()[0]==1
        assert db.execute("SELECT status FROM marketing_publication_v1 WHERE id='slot'").fetchone()[0]=="PUBLISHED"
        with pytest.raises(HTTPException):
            importer.attach(db,"mp","t0",importer.AttachStory(media_id="999",revision=0,confirm=True),"123",record)

def test_import_not_limited_to_lecture_campaign(store):
    connect,draft,_=store
    with connect() as db:
        generic=draft.model_copy(update={"sales_algorithm":None,"crm_campaign_id":None,"story_counts":None})
        db.execute("UPDATE marketing_campaign_v1 SET draft_json=?,product_digest=? WHERE id='mp'",
                   (generic.model_dump_json(),core.digest(core.facts(db,generic))))
        db.commit()
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE).isoformat()
        record={"media_id":"888","timestamp":stamp,"provenance":"instagram_active_story"}
        result=importer.attach(db,"mp","t0",importer.AttachStory(media_id="888",revision=0,confirm=True),"123",record)
        assert result["status"]=="PUBLISHED"

def test_four_day_quality_gate_is_scoped_to_stories():
    plan = [{"day": d["day"], "stage": d["stage"], "text": "Approved editorial guidance"}
            for d in method.DAYS]
    payload = {"editorial_plan": plan}
    generic = lambda payload, product: ["missing_seven_day_plan", "other_policy_issue"]
    assert method.campaign_quality_issues(payload, {}, generic, method.KEY) == ["other_policy_issue"]
    assert method.campaign_quality_issues(payload, {}, generic) == ["missing_seven_day_plan", "other_policy_issue"]
    assert method.campaign_quality_issues(payload, {}, generic, "other") == ["missing_seven_day_plan", "other_policy_issue"]
    assert method.campaign_quality_issues(payload, {}, lambda p, x: ["missing_seven_day_plan"], method.KEY) == []


@pytest.mark.parametrize("plan", [None, [], [{"day": 0, "stage": "intrigue", "text": "x"}]])
def test_four_day_gate_rejects_missing_or_incomplete_plan(plan):
    issues = method.campaign_quality_issues({"editorial_plan": plan}, {},
              lambda p, x: ["missing_seven_day_plan"], method.KEY)
    assert "missing_seven_day_plan" in issues
    assert "invalid_stories_four_day_plan" in issues


def test_four_day_gate_rejects_wrong_stage_or_empty_text():
    plan = [{"day": d["day"], "stage": d["stage"], "text": "Guidance"} for d in method.DAYS]
    assert method.validate_editorial_plan(plan) == []
    plan[1]["stage"] = "close"
    assert method.validate_editorial_plan(plan) == ["invalid_stories_four_day_plan"]
    plan[1]["stage"] = "offer"
    plan[1]["text"] = " "
    assert method.validate_editorial_plan(plan) == ["invalid_stories_four_day_plan"]

def test_render_archive_replay_and_fire_candidates(store, monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    connect,draft,_=store
    monkeypatch.delenv("MARKETING_META_BRIDGE_ENABLED",raising=False)
    monkeypatch.delenv("MARKETING_META_ACCOUNT_IDS",raising=False)
    monkeypatch.setenv("IG_USER_ID","123")
    pages=[]
    def gateway(path,params=None):
        pages.append((path,params))
        if path.endswith("/instagram-stories"):
            raise HTTPException(502,"Render gateway HTTP 404")
        assert path=="/api/meta-queue/history"
        if params["after_id"]==0:
            return {"events":[{"id":10,"payload":{"object":"instagram","entry":[
                {"id":"123","messaging":[
                    {"sender":{"id":"789"},"recipient":{"id":"123"},"timestamp":1796310000000,
                     "message":{"mid":"m1","text":"🔥","reply_to":{"story":{"id":"456"}}}},
                    {"sender":{"id":"789"},"recipient":{"id":"123"},"timestamp":1796310000000,
                     "message":{"mid":"m2","text":"🔥","reply_to":{"story":{"id":"456"}}}},
                    {"sender":{"id":"888"},"recipient":{"id":"123"},"timestamp":1796310000000,
                     "message":{"mid":"m3","text":"🔥"}},
                    {"sender":{"id":"888"},"recipient":{"id":"123"},"timestamp":1796310000000,
                     "message":{"mid":"m4","text":"🔥","reply_to":{"story":{"id":"456"}}}},
                ]},
                {"id":"999","messaging":[{"sender":{"id":"777"},"recipient":{"id":"999"},
                  "message":{"mid":"wrong","text":"🔥","reply_to":{"story":{"id":"456"}}}}]}
            ]}}],"has_more":True}
        return {"events":[],"has_more":False}
    monkeypatch.setattr(bridge,"gateway_get",gateway)
    with connect() as db:
        assert bridge.replay(db)["enabled"] is False
        result=bridge.replay(db,manual=True)
        assert result["story_replies"]==3 and result["scanned"]==1 and result["after_id"]==10
        assert bridge.replay(db,manual=True)["scanned"]==0
        items=importer.candidates(db,"123")["items"]
        assert len(items)==1 and items[0]["media_id"]=="456"
        assert items[0]["fire_count"]==2 and items[0]["event_count"]==3
        assert items[0]["first_reply_at"] is not None
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE).replace(tzinfo=None)
        result=importer.attach(db,"mp","t0",importer.AttachStory(media_id="456",revision=0,local_time=stamp,confirm=True),"123",items[0])
        assert result["status"]=="PUBLISHED"
        assert reconcile_unmatched(db)==3
        assert reconcile_unmatched(db)==0
        assert db.execute("SELECT COUNT(DISTINCT actor_id) FROM marketing_event_v1 WHERE campaign_id='mp'").fetchone()[0]==2
        from marketing_funnel_bridge_v1 import interested_contacts
        contacts=interested_contacts(db,"mp")
        assert len(contacts)==2
        assert {x["actor_id"]:x["reaction_count"] for x in contacts}=={"789":2,"888":1}
        assert all(x["status"]=="IDENTITY_REVIEW_REQUIRED" for x in contacts)
        db.execute("CREATE TABLE crm_identities(platform TEXT, external_id TEXT, contact_id TEXT)")
        db.execute("INSERT INTO crm_identities VALUES('instagram','789','contact-1')")
        contacts=interested_contacts(db,"mp")
        assert next(x for x in contacts if x["actor_id"]=="789")["contact_id"]=="contact-1"
        assert next(x for x in contacts if x["actor_id"]=="789")["status"]=="INTEREST_ONLY"
    assert all(path.startswith("/api/meta-queue/") for path,_ in pages)


def test_render_active_stories_reject_account_mismatch(monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    monkeypatch.setattr(bridge,"gateway_get",lambda path: {
        "ok":True,"account_id":"999","data":[{"id":"456","timestamp":"2026-12-04T12:00:00Z"}]})
    assert importer.active_stories("123")[0]==[]


def test_render_active_stories_uses_gateway(monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    calls=[]
    def get(path):
        calls.append(path)
        return {"ok":True,"account_id":"123","data":[{"id":"456","timestamp":"2026-12-04T12:00:00Z","media_type":"IMAGE"}]}
    monkeypatch.setattr(bridge,"gateway_get",get)
    rows,warning=importer.active_stories("123")
    assert warning is None and rows[0]["media_id"]=="456"
    assert calls==["/api/meta-queue/instagram-stories"]

def test_story_preview_archive_backfills_without_duplicate_events(store, monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    connect,draft,_=store
    monkeypatch.setenv("IG_USER_ID","123")
    monkeypatch.delenv("MARKETING_META_ACCOUNT_IDS",raising=False)
    url="https://scontent.cdninstagram.com/example.jpg"
    with connect() as db:
        event=ingest_verified(db,platform="instagram",account_id="123",event_key="message:m1",
            external_post_id="456",event_type="message",actor_id="789",comment_text="🔥")
        db.execute("CREATE TABLE marketing_meta_cursor_v1(id INTEGER PRIMARY KEY,after_id INTEGER)")
        db.execute("INSERT INTO marketing_meta_cursor_v1 VALUES(1,99)")
        db.commit()
        calls=[]
        def history(after_id,limit):
            calls.append(after_id)
            if after_id:
                return {"events":[],"has_more":False}
            return {"events":[{"id":10,"payload":{"object":"instagram","entry":[
                {"id":"123","messaging":[{"sender":{"id":"789"},"recipient":{"id":"123"},
                 "timestamp":1796310000000,"message":{"mid":"m1","text":"🔥",
                 "reply_to":{"story":{"id":"456","url":url}}}}]}]}}],"has_more":False}
        monkeypatch.setattr(bridge,"history_batch",history)
        assert bridge.replay(db,manual=True)["scanned"]==1
        assert bridge.replay(db,manual=True)["scanned"]==0
        assert calls==[0,10]
        assert db.execute("SELECT COUNT(*) FROM marketing_event_v1").fetchone()[0]==1
        assert db.execute("SELECT after_id FROM marketing_meta_cursor_v1").fetchone()[0]==99
        detail=importer.story_details(db,"123","456")
        assert detail["preview_url"]==url
        assert detail["original_text"] is None
        assert detail["total_replies"]==1
        assert detail["replies"][0]["actor_id"]=="789"
        assert detail["replies"][0]["text"]=="🔥"
        assert importer.story_details(db,"999","456")["replies"]==[]
        assert importer.story_details(db,"123","999")["preview_url"] is None


@pytest.mark.parametrize("url",["http://cdninstagram.com/x","https://cdninstagram.com.evil.example/x",
    "https://evil.example/x","https://user@cdninstagram.com/x","javascript:alert(1)"])
def test_story_preview_rejects_untrusted_url(url):
    from marketing_meta_bridge_v1 import safe_story_url
    assert safe_story_url(url) is None

def test_story_gallery_groups_replies_per_story_and_person(store, monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    connect,draft,_=store
    monkeypatch.setattr(bridge,"gateway_get",lambda path: {"ok":False,"reason":"NOT_DEPLOYED"})
    with connect() as db:
        for i,(media,actor,text) in enumerate([
            ("456","789","🔥"),("456","789","🔥"),("456","888","🔥"),
            ("456","888","Ціна?"),("999","789","🔥")]):
            ingest_verified(db,platform="instagram",account_id="123",event_key=f"message:g{i}",
                external_post_id=media,event_type="message",actor_id=actor,comment_text=text)
        db.execute("UPDATE marketing_event_v1 SET source_story_url=? WHERE external_post_id='456'",
            ("https://scontent.cdninstagram.com/example.jpg",))
        db.commit()
        gallery={row["media_id"]:row for row in importer.candidates(db,"123")["items"]}
        assert gallery["456"]["fire_count"]==2
        assert gallery["456"]["event_count"]==4
        assert gallery["456"]["archive_preview_url"]=="https://scontent.cdninstagram.com/example.jpg"
        assert gallery["999"]["fire_count"]==1
        detail=importer.story_details(db,"123","456")
        groups={person["actor_id"]:person for person in detail["responders"]}
        assert set(groups)=={"789","888"}
        assert groups["789"]["fire_count"]==2
        assert groups["888"]["fire_count"]==1
        assert len(groups["888"]["replies"])==2
        assert len(importer.story_details(db,"123","999")["responders"])==1

def test_story_original_resolution_uses_render_and_exact_id(store, monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    connect,draft,_=store
    with connect() as db:
        ingest_verified(db,platform="instagram",account_id="123",event_key="message:m1",
            external_post_id="456",event_type="message",actor_id="789",comment_text="🔥")
        calls=[]
        def gateway(path,params=None):
            calls.append((path,params))
            return {"ok":True,"account_id":"123","media_id":"456","media_type":"VIDEO",
                "media_url":"https://lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=123",
                "thumbnail_url":"https://scontent.cdninstagram.com/example.jpg",
                "permalink":"https://www.instagram.com/stories/testuser/123456/?utm_source=x"}
        monkeypatch.setattr(bridge,"gateway_get",gateway)
        result=importer.resolve_story(db,"123","456")
        assert result["ok"] and result["permalink"]=="https://www.instagram.com/stories/testuser/123456/"
        assert result["media_url"].startswith("https://lookaside.fbsbx.com/")
        assert calls==[("/api/meta-queue/instagram-story-detail",{"media_id":"456","message_id":"m1"})]
        monkeypatch.setattr(bridge,"gateway_get",lambda *a,**k: {"ok":True,"account_id":"999","media_id":"456"})
        assert importer.resolve_story(db,"123","456")["reason"]=="STORY_ID_MISMATCH"


@pytest.mark.parametrize("value",["https://www.instagram.com/stories/testuser/",
    "https://www.instagram.com/p/ABC/","https://instagram.com.evil.example/stories/user/123/",
    "https://instagram.com/stories/user/123/extra","http://instagram.com/stories/user/123/"])
def test_story_original_link_rejects_nonexact_url(value):
    assert importer.instagram_permalink(value) is None


def test_gallery_returns_archived_verified_permalink(store,monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    connect,draft,_=store
    monkeypatch.setattr(bridge,"gateway_get",lambda *a,**k: {"ok":False,"reason":"NOT_DEPLOYED"})
    with connect() as db:
        ingest_verified(db,platform="instagram",account_id="123",event_key="message:link",
            external_post_id="456",event_type="message",actor_id="789",comment_text="🔥")
        db.execute("UPDATE marketing_event_v1 SET source_story_permalink=? WHERE event_key='message:link'",
            ("https://www.instagram.com/stories/testuser/123456/",))
        db.commit()
        items=importer.candidates(db,"123")["items"]
        assert items[0]["permalink"]=="https://www.instagram.com/stories/testuser/123456/"

@pytest.mark.parametrize("store",[1],indirect=True)
def test_fire_interest_enrolls_once_and_waits_for_verified_offer(store,monkeypatch):
    from marketing_funnel_bridge_v1 import enroll_interest, waiting_contacts, collect, candidates
    import crm_instagram_outbox_v1 as outbox
    connect,draft,_=store
    monkeypatch.setattr(outbox,"_eligible",lambda actor: actor=="789")
    with connect() as db:
        db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY, display_name TEXT)")
        db.execute("CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT)")
        db.execute("INSERT INTO crm_contacts VALUES('contact-1','Name')")
        db.execute("INSERT INTO crm_identities VALUES('instagram','789','contact-1')")
        db.execute("ALTER TABLE crm_marketing_campaign_drafts_v3 ADD COLUMN updated_at TEXT DEFAULT 'rev'")
        db.commit()
        for i,actor in enumerate(("789","789","888")):
            ingest_verified(db,platform="instagram",account_id="123",event_key=f"message:fire{i}",
                external_post_id="456",event_type="message",actor_id=actor,comment_text="🔥")
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE).isoformat()
        importer.attach(db,"mp","t0",importer.AttachStory(media_id="456",revision=0,confirm=True),
            "123",{"media_id":"456","timestamp":stamp,"provenance":"instagram_active_story"})
        assert reconcile_unmatched(db)==3
        assert enroll_interest(db,"mp")=={"enrolled":1,"waiting":1,"unresolved":1}
        assert enroll_interest(db,"mp")=={"enrolled":0,"waiting":1,"unresolved":1}
        assert candidates(db,"mp")==[]
        waiting=waiting_contacts(db,"mp")
        assert len(waiting)==1 and waiting[0]["contact_id"]=="contact-1"
        assert waiting[0]["stage"]=="WAITING_FOR_REQUEST"
        db.execute("UPDATE marketing_campaign_v1 SET status='ACTIVE' WHERE id='mp'")
        db.commit()
        assert collect(db,"mp")==[]
        # A separate verified day-one offer response promotes the same contact.
        brief=json.loads(db.execute("SELECT brief_json FROM marketing_content_v1 WHERE id='t1'").fetchone()[0])
        assert brief["campaign_day"]==1
        day_one=datetime.combine(draft.start_date+timedelta(days=1),datetime.min.time(),ZONE).isoformat()
        importer.attach(db,"mp","t1",importer.AttachStory(media_id="457",revision=0,confirm=True),
            "123",{"media_id":"457","timestamp":day_one,"provenance":"instagram_active_story"})
        request=ingest_verified(db,platform="instagram",account_id="123",event_key="message:request",
            external_post_id="457",event_type="message",actor_id="789",comment_text="+")
        rows=collect(db,"mp")
        assert len(rows)==1 and rows[0]["event_id"]==request["id"]
        assert rows[0]["stage"]=="REQUEST_READY" and rows[0]["interest_event_id"]
        assert waiting_contacts(db,"mp")==[]
        assert len(collect(db,"mp"))==1

def test_direct_recovery_only_matches_owned_published_story():
    from marketing_meta_bridge_v1 import direct_story_events
    published={"456":datetime(2026,12,3,12,tzinfo=timezone.utc)}
    base={"id":"m1","from":{"id":"789"},"to":{"data":[{"id":"123"}]},
          "created_time":"2026-12-03T13:00:00+00:00","message":"🔥",
          "story":[{"id":"456","link":"https://scontent.cdninstagram.com/example.jpg"}]}
    messages=[base,dict(base,id="wrong_story",story=[{"id":"999"}]),
              dict(base,id="no_story",story=[]),dict(base,id="outbound",**{"from":{"id":"123"}}),
              dict(base,id="wrong_recipient",to={"data":[{"id":"999"}]}),
              dict(base,id="too_early",created_time="2026-12-03T11:00:00+00:00")]
    result=list(direct_story_events({"account_id":"123","page_id":"111","data":messages},"123",published))
    assert len(result)==1 and result[0]["event_key"]=="message:m1"
    assert result[0]["external_post_id"]=="456" and result[0]["comment_text"]=="🔥"
    with pytest.raises(HTTPException):
        list(direct_story_events({"account_id":"999","data":messages},"123",published))


def test_direct_recovery_imports_missing_reaction_idempotently(store,monkeypatch):
    from marketing_meta_bridge_v1 import recover_direct_page
    import marketing_meta_bridge_v1 as bridge
    connect,draft,_=store
    monkeypatch.setenv("IG_USER_ID","123")
    stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE)
    reply=(stamp+timedelta(minutes=1)).isoformat()
    def gateway(path,params=None):
        assert path=="/api/meta-queue/instagram-history-page"
        if params["kind"]=="conversations":
            return {"ok":True,"account_id":"123","data":[{"id":"conversation1"}],"has_more":False}
        assert params["include_story"]=="true"
        return {"ok":True,"account_id":"123","page_id":"111","data":[
            {"id":"m1","from":{"id":"789"},"to":{"data":[{"id":"123"}]},
             "created_time":reply,"message":"🔥","story":[{"id":"456"}]}]}
    monkeypatch.setattr(bridge,"gateway_get",gateway)
    with connect() as db:
        db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,display_name TEXT)")
        db.execute("CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT)")
        db.execute("INSERT INTO crm_contacts VALUES('contact-1','Name')")
        db.execute("INSERT INTO crm_identities VALUES('instagram','789','contact-1')")
        db.commit()
        importer.attach(db,"mp","t0",importer.AttachStory(media_id="456",revision=0,confirm=True),
            "123",{"media_id":"456","timestamp":stamp.isoformat(),"provenance":"instagram_active_story"})
        assert recover_direct_page(db,"mp")["enrolled"]==1
        assert recover_direct_page(db,"mp")["enrolled"]==0
        assert db.execute("SELECT COUNT(*) FROM marketing_event_v1").fetchone()[0]==1
        assert db.execute("SELECT stage FROM marketing_funnel_candidate_v1").fetchone()[0]=="WAITING_FOR_REQUEST"

@pytest.mark.parametrize("store",[1],indirect=True)
def test_storytelling_import_multiple_frames_same_day_and_idempotent(store):
    connect,draft,_=store
    with connect() as db:
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE)
        records={str(n):{"media_id":str(n),"timestamp":(stamp+timedelta(minutes=i)).isoformat(),
                         "provenance":"instagram_active_story","media_type":kind}
                 for i,(n,kind) in enumerate([(456,"IMAGE"),(457,"VIDEO"),(458,"IMAGE")])}
        body=importer.AttachStorytelling(date=draft.start_date,confirm=True,items=[
            {"media_id":"456","content_id":"t0","revision":0,"actual_text":"Інтрига"},
            {"media_id":"457","actual_text":"Відео"},
            {"media_id":"458","actual_text":"Фото"}])
        for i,mid in enumerate(records):
            ingest_verified(db,platform="instagram",account_id="123",event_key=f"message:batch{i}",
                external_post_id=mid,event_type="message",actor_id="789",comment_text="🔥")
        result=importer.attach_storytelling(db,"mp",body,"123",records)
        assert result["imported"]==3 and result["outbound"] is False
        assert reconcile_unmatched(db)==3
        assert db.execute("SELECT COUNT(*) FROM marketing_publication_v1 WHERE status='PUBLISHED'").fetchone()[0]==3
        tasks=[content.get(db,"mp",x["content_id"]) for x in result["items"]]
        assert [x["brief"]["story_index"] for x in tasks]==[1,2,3]
        assert all(x["brief"]["campaign_day"]==0 for x in tasks)
        assert not tasks[0]["brief"].get("actual_only")
        assert [x["brief"]["imported_media_type"] for x in tasks[1:]]==["VIDEO","IMAGE"]
        assert all(x["existing_story"] for x in tasks)
        assert core.read(db,"mp")["draft"]["story_counts"]==[1,2,4,3]
        assert importer.attach_storytelling(db,"mp",body,"123",{})["already_linked"]==3
        assert db.execute("SELECT COUNT(*) FROM marketing_imported_story_v1").fetchone()[0]==3
        from marketing_funnel_bridge_v1 import interested_contacts
        contacts=interested_contacts(db,"mp")
        assert len(contacts)==1 and contacts[0]["reaction_count"]==3


@pytest.mark.parametrize("store",[1],indirect=True)
def test_storytelling_rolls_back_all_frames_if_one_has_wrong_date(store):
    connect,draft,_=store
    with connect() as db:
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE)
        records={"456":{"media_id":"456","timestamp":stamp.isoformat(),"provenance":"instagram_active_story"},
                 "457":{"media_id":"457","timestamp":(stamp+timedelta(days=1)).isoformat(),
                        "provenance":"instagram_active_story"}}
        body=importer.AttachStorytelling(date=draft.start_date,confirm=True,items=[
            {"media_id":"456","content_id":"t0","revision":0},{"media_id":"457"}])
        original=core.read(db,"mp")
        with pytest.raises(HTTPException):
            importer.attach_storytelling(db,"mp",body,"123",records)
        assert db.execute("SELECT COUNT(*) FROM marketing_publication_v1").fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM marketing_imported_story_v1").fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM marketing_content_v1").fetchone()[0]==10
        assert core.read(db,"mp")["revision"]==original["revision"]
        assert content.get(db,"mp","t0")["revision"]==0


def test_storytelling_rejects_duplicate_media_or_plan_target(store):
    connect,draft,_=store
    with connect() as db:
        for items in [[{"media_id":"456"},{"media_id":"456"}],
                      [{"media_id":"456","content_id":"t0","revision":0},
                       {"media_id":"457","content_id":"t0","revision":0}]]:
            body=importer.AttachStorytelling(date=draft.start_date,confirm=True,items=items)
            with pytest.raises(HTTPException):
                importer.attach_storytelling(db,"mp",body,"123",{})
        assert db.execute("SELECT COUNT(*) FROM marketing_imported_story_v1").fetchone()[0]==0

@pytest.mark.parametrize("store",[1],indirect=True)
def test_storytelling_sequence_uses_actual_time_not_click_order(store):
    connect,draft,_=store
    with connect() as db:
        stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE)
        records={
            "456":{"media_id":"456","timestamp":(stamp+timedelta(minutes=3)).isoformat(),
                   "provenance":"instagram_active_story"},
            "457":{"media_id":"457","timestamp":(stamp+timedelta(minutes=2)).astimezone(timezone.utc).isoformat(),
                   "provenance":"instagram_active_story"},
            "458":{"media_id":"458","timestamp":None,"provenance":"verified_story_reply"}}
        body=importer.AttachStorytelling(date=draft.start_date,confirm=True,items=[
            {"media_id":"456","content_id":"t0","revision":0},
            {"media_id":"457"}])
        result=importer.attach_storytelling(db,"mp",body,"123",records)
        assert [x["media_id"] for x in result["items"]]==["457","456"]
        early=importer.AttachStorytelling(date=draft.start_date,confirm=True,items=[
            {"media_id":"458","local_time":(stamp+timedelta(minutes=1)).replace(tzinfo=None)}])
        extra=importer.attach_storytelling(db,"mp",early,"123",records)
        ids=[extra["items"][0]["content_id"]]+[x["content_id"] for x in result["items"]]
        tasks=[content.get(db,"mp",tid) for tid in ids]
        assert [t["existing_story"]["storytelling_index"] for t in tasks]==[1,2,3]
        assert all(t["existing_story"]["storytelling_count"]==3 for t in tasks)
        assert content.get(db,"mp","t0")["brief"]["story_index"]==1
        assert core.read(db,"mp")["draft"]["story_counts"]==[1,2,4,3]
        assert [x["media_id"] for x in importer.attach_storytelling(db,"mp",body,"123",{})["items"]]==["457","456"]

@pytest.mark.parametrize("store",[1],indirect=True)
def test_published_day_gallery_restores_previews_and_exact_contact_stages(store,monkeypatch):
    from marketing_funnel_bridge_v1 import enroll_interest
    connect,draft,_=store
    stamp=datetime.combine(draft.start_date,datetime.min.time(),ZONE)
    saved_url="https://scontent.cdninstagram.com/example.jpg"
    permalink="https://www.instagram.com/stories/testuser/123456/"
    records={
        "456":{"media_id":"456","timestamp":stamp.isoformat(),"provenance":"instagram_active_story",
               "media_type":"IMAGE","media_url":saved_url,"permalink":permalink},
        "457":{"media_id":"457","timestamp":(stamp+timedelta(minutes=1)).isoformat(),
               "provenance":"instagram_active_story","media_type":"VIDEO"}}
    monkeypatch.setattr(importer,"active_stories",lambda account: ([],None))
    with connect() as db:
        db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,display_name TEXT)")
        db.execute("CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT)")
        db.execute("INSERT INTO crm_contacts VALUES('contact-1','Name')")
        db.execute("INSERT INTO crm_identities VALUES('instagram','789','contact-1')")
        db.commit()
        body=importer.AttachStorytelling(date=draft.start_date,confirm=True,items=[
            {"media_id":"457"},{"media_id":"456","content_id":"t0","revision":0}])
        importer.attach_storytelling(db,"mp",body,"123",records)
        for i,(mid,actor) in enumerate([("456","789"),("456","789"),("457","888")]):
            ingest_verified(db,platform="instagram",account_id="123",event_key=f"message:gallery{i}",
                external_post_id=mid,event_type="message",actor_id=actor,comment_text="🔥")
        reconcile_unmatched(db)
        assert enroll_interest(db,"mp")["enrolled"]==1
        day=importer.published_day(db,"mp",draft.start_date.isoformat(),"123")["items"]
        assert [x["media_id"] for x in day]==["456","457"]
        assert [x["index"] for x in day]==[1,2]
        assert day[0]["media_url"]==saved_url and day[0]["permalink"]==permalink
        assert day[0]["fire_count"]==1 and day[0]["total_replies"]==2
        assert day[0]["responders"][0]["funnel_stage"]=="WAITING_FOR_REQUEST"
        assert day[1]["responders"][0]["funnel_stage"]=="IDENTITY_REVIEW_REQUIRED"
        assert not importer.published_day(db,"mp",draft.start_date.isoformat(),"999")["items"]
        assert not importer.published_day(db,"mp",(draft.start_date+timedelta(days=1)).isoformat(),"123")["items"]

@pytest.mark.parametrize("store",[1],indirect=True)
def test_referral_bound_to_offer_exact_id_and_deduplicated(store,monkeypatch):
    import marketing_meta_bridge_v1 as bridge
    from marketing_funnel_bridge_v1 import collect
    import crm_instagram_outbox_v1 as outbox
    connect,draft,_=store
    day=draft.start_date+timedelta(days=1)
    stamp=datetime.combine(day,datetime.min.time(),ZONE)
    click=stamp+timedelta(seconds=1)
    monkeypatch.setattr(outbox,"_eligible",lambda actor: actor=="789")
    monkeypatch.setenv("IG_USER_ID","123")
    monkeypatch.delenv("MARKETING_META_ACCOUNT_IDS",raising=False)
    event={"sender":{"id":"789"},"recipient":{"id":"123"},"timestamp":int(click.timestamp()*1000),
           "referral":{"ref":"horary_story_day1","source":"SHORTLINK","type":"OPEN_THREAD"}}
    payload={"object":"instagram","entry":[{"id":"123","changes":[{"field":"messaging_referral","value":event}]}]}
    with connect() as db:
        importer.attach(db,"mp","t1",importer.AttachStory(media_id="456",revision=0,confirm=True),"123",
                        {"media_id":"456","timestamp":stamp.isoformat(),"provenance":"instagram_active_story"})
        assert list(bridge.referral_events(db,payload,{"123"}))==[]
        importer.bind_story_referral(db,"mp","123","456",importer.StoryReferralBinding(ref="horary_story_day1",expires_on=day+timedelta(days=3)))
        assert len(list(bridge.referral_events(db,payload,{"123"})))==1
        for wrong in [dict(event,recipient={"id":"999"}),dict(event,timestamp=233445667),
                      dict(event,referral=dict(event["referral"],ref="this_is_a_sample_ref_param"))]:
            assert list(bridge.referral_events(db,{"object":"instagram","entry":[{"id":"123","messaging":[wrong]}]},{"123"}))==[]
        monkeypatch.setattr(bridge,"history_batch",lambda after_id,limit: {"events":[{"id":10,"payload":payload},{"id":11,"payload":payload}] if not after_id else [],"has_more":False})
        assert bridge.replay(db,manual=True)["referrals"]==2
        assert db.execute("SELECT COUNT(*) FROM marketing_event_v1 WHERE event_type='referral' AND external_post_id='456'").fetchone()[0]==1
        assert importer.story_details(db,"123","456")["responders"][0]["replies"][0]["text"].startswith("➕")
        db.execute("ALTER TABLE crm_marketing_campaign_drafts_v3 ADD COLUMN updated_at TEXT DEFAULT 'rev'")
        db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,display_name TEXT)")
        db.execute("CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT)")
        db.execute("INSERT INTO crm_contacts VALUES('contact-1','Name')")
        db.execute("INSERT INTO crm_identities VALUES('instagram','789','contact-1')")
        db.execute("UPDATE marketing_campaign_v1 SET status='ACTIVE' WHERE id='mp'")
        db.commit()
        assert len(collect(db,"mp"))==1
        assert len(collect(db,"mp"))==1
        assert db.execute("SELECT stage FROM marketing_funnel_candidate_v1").fetchone()[0]=="REQUEST_READY"

@pytest.mark.parametrize("store",[2],indirect=True)
def test_manual_sticker_import_is_scoped_idempotent_and_never_fakes_webhook(store,monkeypatch):
    from marketing_funnel_bridge_v1 import collect
    import crm_instagram_outbox_v1 as outbox
    connect,draft,_=store
    day=draft.start_date+timedelta(days=1)
    stamp=datetime.combine(day,datetime.min.time(),ZONE)
    monkeypatch.setattr(outbox,"_eligible",lambda actor: actor=="789")
    with connect() as db:
        importer.attach(db,"mp","t1",importer.AttachStory(media_id="456",revision=0,confirm=True),"123",
                        {"media_id":"456","timestamp":stamp.isoformat(),"provenance":"instagram_active_story"})
        db.execute("ALTER TABLE crm_marketing_campaign_drafts_v3 ADD COLUMN updated_at TEXT DEFAULT 'rev'")
        db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,display_name TEXT)")
        db.execute("CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT)")
        db.execute("INSERT INTO crm_contacts VALUES('contact-1','rolloboy_ai')")
        db.execute("INSERT INTO crm_identities VALUES('instagram','789','contact-1')")
        db.commit()
        body=importer.ManualStickerImport(usernames=["@rolloboy_ai","ROLLOBOY_AI","unknown.user"],confirm=True)
        assert importer.import_manual_stickers(db,"mp","123","456",body)["added"]==2
        assert importer.import_manual_stickers(db,"mp","123","456",body)["added"]==0
        assert db.execute("SELECT COUNT(*) FROM marketing_event_v1").fetchone()[0]==0
        assert db.execute("SELECT stage FROM marketing_funnel_candidate_v1").fetchone()[0]=="MANUAL_CONTACT_REQUIRED"
        assert {x["stage"] for x in importer.manual_sticker_contacts(db,"mp")}=={"MANUAL_CONTACT_REQUIRED","IDENTITY_REVIEW_REQUIRED"}
        with pytest.raises(HTTPException):
            importer.import_manual_stickers(db,"mp","999","456",body)
        with pytest.raises(HTTPException):
            importer.import_manual_stickers(db,"mp","123","456",importer.ManualStickerImport(usernames=["rolloboy_ai"]))
        db.execute("UPDATE marketing_campaign_v1 SET status='ACTIVE' WHERE id='mp'")
        db.commit()
        assert collect(db,"mp")==[]
        ingest_verified(db,platform="instagram",account_id="123",event_key="message:actual-plus",
                        external_post_id="456",event_type="message",actor_id="789",comment_text="+")
        assert len(collect(db,"mp"))==1
        assert db.execute("SELECT COUNT(*) FROM marketing_funnel_candidate_v1").fetchone()[0]==1
        assert next(x for x in importer.manual_sticker_contacts(db,"mp") if x["username"]=="rolloboy_ai")["stage"]=="REQUEST_READY"

@pytest.mark.parametrize("store",[1],indirect=True)
def test_single_live_test_prepares_only_verified_recent_plus_without_activation(store,monkeypatch):
    from marketing_funnel_bridge_v1 import prepare_single_test,TestRecipient
    import crm_instagram_outbox_v1 as outbox
    connect,draft,_=store
    day=draft.start_date+timedelta(days=1)
    stamp=datetime.combine(day,datetime.min.time(),ZONE)
    monkeypatch.setattr(outbox,"_eligible",lambda actor: actor in ("789","888"))
    with connect() as db:
        importer.attach(db,"mp","t1",importer.AttachStory(media_id="456",revision=0,confirm=True),"123",
                        {"media_id":"456","timestamp":stamp.isoformat(),"provenance":"instagram_active_story"})
        db.execute("ALTER TABLE crm_marketing_campaign_drafts_v3 ADD COLUMN updated_at TEXT DEFAULT 'rev'")
        db.execute("CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,display_name TEXT)")
        db.execute("CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT)")
        for actor in ("789","888"):
            db.execute("INSERT INTO crm_contacts VALUES(?,?)",(actor,actor))
            db.execute("INSERT INTO crm_identities VALUES('instagram',?,?)",(actor,actor))
        db.commit()
        for actor in ("789","888"):
            e=ingest_verified(db,platform="instagram",account_id="123",event_key="message:"+actor,
                             external_post_id="456",event_type="message",actor_id=actor,comment_text="+")
            db.execute("UPDATE marketing_event_v1 SET source_event_at=? WHERE id=?",(datetime.now(timezone.utc).isoformat(),e["id"]))
        db.commit()
        with pytest.raises(HTTPException):
            prepare_single_test(db,"mp",TestRecipient(actor_id="789",media_id="456"))
        with pytest.raises(HTTPException):
            prepare_single_test(db,"mp",TestRecipient(actor_id="789",media_id="999",confirm=True))
        before=core.read(db,"mp")["status"]
        candidate=prepare_single_test(db,"mp",TestRecipient(actor_id="789",media_id="456",confirm=True))
        assert candidate["contact_id"]=="789" and candidate["outbound"] is False
        assert core.read(db,"mp")["status"]==before
        assert db.execute("SELECT COUNT(*) FROM marketing_funnel_candidate_v1").fetchone()[0]==1
