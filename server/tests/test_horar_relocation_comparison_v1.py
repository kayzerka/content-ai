import json
import pytest
from services.horary.relocation_comparison_v1 import normalize,TOPIC
from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest,validate_recommendation
from services.horary.modern_house_primary_v1 import apply_primary
from services.horary.complex_role_graph_v78 import plan
from services.horary.models import ChartCalculationRequest,CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.manual_multi_role_v1 import catalogue,build_graph

QUESTION="Чи варто мені переїжджати в 2027 році в іншу квартиру, щоб бути ближче до Ілонки, яка буде навчатися в ліцеї у Кракові?"

def fixture(question=QUESTION,intent="ADVISABILITY"):
    g=SemanticQuestionGraph.model_validate_json(json.dumps(dict(normalized_question=question,
        subject_scope="SELF",subject_label="Я",subject_relationship=None,matter_code="HOME_LAND",
        matter_description="Переїзд",event_kind="STATE",event_description="Рішення",
        question_intent=intent,timing_intent="NONE",qualifiers=["TIMING_HORIZON:2027"],
        entities=[dict(entity_id="q",label="Я",kind="PERSON",role="SUBJECT"),dict(entity_id="home",label="Житло",kind="OTHER",role="MATTER")],
        relations=[dict(source_id="q",target_id="home",relation="HAS_MATTER")],
        knowledge_path=[dict(topic="HOME_LAND",owner_id="q",target_id="home")]),ensure_ascii=False))
    q=HouseAssistantRequest(question=question,subject_mode="SELF",questioner_perspective="CLIENT_IS_QUERENT")
    return g,q

def assert_roles(p):
    assert [(b["topic"],b["subject_house"],b["matter_house"],b["intent"]) for b in p["branches"]]==[
        ("HOME_LAND",1,4,"QUALITY"),(TOPIC,1,7,"QUALITY")]
    assert p["intent"]=="COMPARISON" and p["axis"]=="GENERAL_CONDITION"
    assert p["combined_event_policy"] is False

@pytest.mark.parametrize("question",[QUESTION,"Чи варто переїхати в новий будинок?","Should I move to another apartment?","Стоит ли переехать в другую квартиру?"])
def test_original_question_and_roles(question):
    g,q=fixture(question);n=normalize(g,q)
    assert n.normalized_question==question and n.qualifiers==["TIMING_HORIZON:2027","HORAR_RELOCATION_COMPARISON_V1","REQUESTED_INTENT:ADVISABILITY"]
    assert_roles(plan(n,q))

@pytest.mark.parametrize("question,intent",[
    ("Чи переїду я в іншу квартиру?","EVENT"),("Чи варто купувати квартиру?","ADVISABILITY"),
    ("Чи варто мені ремонтувати квартиру?","ADVISABILITY"),("Чи варто мені змінити роботу?","ADVISABILITY")])
def test_unrelated_route_unchanged(question,intent):
    g,q=fixture(question,intent);assert normalize(g,q)==g

def test_manual_topic_registered():
    assert next(t for t in catalogue() if t["code"]==TOPIC)["house"]==7

def request_dict():
    return {"question":QUESTION,"event":{"datetime":"2026-12-10T15:39:00+01:00","timezone":"Europe/Warsaw","latitude":49.8803432,"longitude":20.0905415},
        "house":{"mode":"RADICAL","radical_house":4},"house_selection_source":"MANUAL",
        "include_house_system_comparison":True,"include_doctrine_comparison":True,
        "subject_mode":"SELF","questioner_perspective":"CLIENT_IS_QUERENT"}

def test_manual_original_question():
    raw=request_dict();req=ChartCalculationRequest.model_validate(raw)
    form=dict(version="HORAR_MANUAL_MULTI_ROLE_V1",confirmed=True,question=QUESTION,root_house=1,
        intent="COMPARISON",logic="INDEPENDENT",axis="GENERAL_CONDITION",criterion="Умови житла",
        rows=[dict(label="Теперішнє житло",topic="HOME_LAND",relative_house=4,owner="ROOT",owner_label="",event_kind="STATE"),
              dict(label="Нове житло",topic=TOPIC,relative_house=7,owner="ROOT",owner_label="",event_kind="STATE")])
    g,q,p=build_graph(req,{},form);assert_roles(p);assert g.normalized_question==QUESTION
    form["rows"][1]["relative_house"]=4
    with pytest.raises(ValueError):build_graph(req,{},form)

def test_real_dobczyce_relocation():
    g,q=fixture();n=normalize(g,q);p=plan(n,q);assert_roles(p)
    rec=resolve_semantic_graph(n,q)
    rec=validate_recommendation(rec.model_copy(update={"semantic_graph":{"source_question":QUESTION,"graph":n.model_dump(mode="json")},"recommendation_hash":None}))
    rec=apply_primary(rec,q)
    assert any(x.get("complex_role_graph")==p for x in rec.alternatives)
    assert rec.house_source not in ("RADICAL","DERIVED")
    raw=request_dict();raw.update(house_recommendation_hash=rec.recommendation_hash,house_assistant_version=rec.assistant_version,
        semantic_metadata={"house_assistant":rec.model_dump(mode="json"),"open_house_operator_confirmed":True,
            "subject_mode":"SELF","questioner_perspective":"CLIENT_IS_QUERENT","proposition_type":"EVENT_OCCURRENCE"})
    result=calculate(ChartCalculationRequest.model_validate(raw));assert isinstance(result,CompletedAnalysis),result
    a=result.analysis.model_dump(mode="json");assert a["question"]==QUESTION
    c=a["semantic_metadata"]["semantic_contract_v75"];assert c["status"]=="COMPLEX_ROLE_GRAPH_SYMBOLIC",c
    ctx=a["doctrine_comparison"]["contextual_judgment_v78"]
    m=ctx["modern_primary"];assert set(m["systems"])=={"REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"}
    for system,rows in m["systems"].items():
        assert set(rows)=={"current_home","new_home"}
        assert rows["current_home"]["binding"]["roles"]["matter"]["radical_house"]==4
        assert rows["new_home"]["binding"]["roles"]["matter"]["radical_house"]==7
        packet=m["canonical_evidence_v3"]["systems"][system]
        cmp=packet["synthesis"]["existing_policy_result"]
        assert cmp["criterion"]=="GENERAL_CONDITION" and cmp["real_world_winner"] is None
        assert cmp["status"] in {"SYMBOLIC_PREFERENCE","NO_UNIQUE_SYMBOLIC_PREFERENCE","EQUAL_EVALUATED_AXIS"}
        assert len(cmp["pairs"])==1
        assert m["canonical_evidence_v3"]["terminal_authority"] is False
        if system in {"REGIOMONTANUS","PLACIDUS"}:
            assert cmp["status"]=="SYMBOLIC_PREFERENCE" and cmp["selected"]=="new_home",cmp
        else:
            assert cmp["status"]=="NO_UNIQUE_SYMBOLIC_PREFERENCE" and cmp["selected"] is None,cmp
    assert m["systems"]["REGIOMONTANUS"]["current_home"]["binding"]["pair"]==["Mercury","Sun"]
    assert m["systems"]["REGIOMONTANUS"]["new_home"]["binding"]["pair"]==["Mercury","Jupiter"]
    from horary_engine.modern_universal_role_graph_v1 import validate
    validate(a,m,m["universal_role_graph_v1"])

def test_financial_criterion_not_replaced_by_general_rank():
    g,q=fixture("Чи варто переїхати в іншу квартиру, щоб платити дешевше?")
    n=normalize(g,q);p=plan(n,q)
    assert p["axis"] is None
    assert p["decision_comparison_v80"]["status"]=="FINANCIAL_CRITERION_NOT_MAPPED"

def test_destination_not_single_property():
    from services.horary.expert_knowledge_v1 import resolve_topic_path
    g,q=fixture()
    step=g.knowledge_path[0].model_copy(update={"topic":TOPIC})
    n=g.model_copy(update={"knowledge_path":[step]})
    with pytest.raises(ValueError):resolve_topic_path(n,1)
