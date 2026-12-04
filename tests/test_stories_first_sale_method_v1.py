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
