import json,os
from pathlib import Path
import pytest
from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
from services.horary.house_assistant import HouseAssistantRequest,validate_recommendation
from services.horary.complex_role_graph_v78 import plan,MARKER
from services.horary.models import ChartCalculationRequest,CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.serialization import analysis_sha256
from services.horary.universal_bridge_v73 import build
from services.horary.chart_explanation import parameter_only_payload
from services.horary.comparison_context_v71 import catalogue

def graph(topics=("HIGHER_EDUCATION","CAREER_OFFICE"),intent="COMPARISON",nested=False):
    es=[dict(entity_id="q",label="SELF",kind="PERSON",role="SUBJECT")]
    rs=[];steps=[];parent="q"
    if nested:
        es.append(dict(entity_id="child",label="Дитина",kind="PERSON",role="RELATED_OWNER"))
        rs.append(dict(source_id="q",target_id="child",relation="HAS_CHILD"))
        steps.append(dict(owner_id="q",target_id="child",topic="CHILD"));parent="child"
    for i,topic in enumerate(topics):
        k="m"+str(i)
        es.append(dict(entity_id=k,label="Предмет "+str(i),kind="OTHER",role="MATTER"))
        rs.append(dict(source_id=parent,target_id=k,relation="HAS_MATTER"))
        steps.append(dict(owner_id=parent,target_id=k,topic=topic))
    return dict(normalized_question="Синтетичне складне питання",subject_scope="SELF",subject_label="SELF",
        subject_relationship=None,matter_code="CAREER",matter_description="Два предмети",
        event_kind="BEGIN" if intent=="EVENT" else "STATE",event_description="Синтетична перевірка",
        question_intent=intent,entities=es,relations=rs,knowledge_path=steps,qualifiers=[],ambiguity=[],
        decision_criterion="Умови",timing_intent="NONE")
def model(raw):return SemanticQuestionGraph.model_validate_json(json.dumps(raw,ensure_ascii=False))
def q(g):return HouseAssistantRequest(question=g.normalized_question,subject_mode="SELF",questioner_perspective="CLIENT_IS_QUERENT")
@pytest.mark.parametrize("topics,nested,houses",[
    (("HIGHER_EDUCATION","CAREER_OFFICE"),False,[(1,9),(1,10)]),
    (("CAREER_OFFICE","OWN_RESOURCES"),True,[(5,2),(5,6)]),
    (("CAREER_OFFICE","CAREER_OFFICE"),False,[(1,10),(1,10)]),
    (("HOME_LAND","RELIGION","COMMUNICATION"),False,[(1,4),(1,9),(1,3)]),
])
def test_role_paths(topics,nested,houses):
    g=model(graph(topics,nested=nested));p=plan(g,q(g))
    assert [(b["subject_house"],b["matter_house"]) for b in p["branches"]]==houses
    assert len({b["id"] for b in p["branches"]})==len(houses)
@pytest.mark.parametrize("defect",["cycle","extra_relation","missing","duplicate","unbound","ambiguity"])
def test_invalid_graph_rejected(defect):
    raw=graph()
    if defect=="cycle":raw["knowledge_path"][0]["owner_id"]="m1"
    if defect=="extra_relation":raw["relations"].append(raw["relations"][0])
    if defect=="missing":raw["knowledge_path"].pop()
    if defect=="duplicate":raw["knowledge_path"].append(raw["knowledge_path"][0])
    if defect=="unbound":raw["entities"].append(dict(entity_id="x",label="X",kind="PERSON",role="RELATED_OWNER"))
    if defect=="ambiguity":raw["ambiguity"]=["unclear"]
    g=model(raw)
    with pytest.raises(ValueError):plan(g,q(g))

def source():return Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))
def actual_request(g,question=None,authors=True,houses=True,mutate=None):
    f=source()/"CAREER.request.json"
    if not f.exists():pytest.fail("Missing original fixture "+str(f))
    raw=json.loads(f.read_text());question=question or g.normalized_question
    qr=HouseAssistantRequest(question=question,subject_mode="SELF",questioner_perspective="CLIENT_IS_QUERENT")
    rec=resolve_semantic_graph(g,qr)
    assert MARKER in rec.reason_codes and len(rec.alternatives)==1,rec
    rec=validate_recommendation(rec.model_copy(update={"semantic_graph":{"source_question":question,"graph":g.model_dump(mode="json")},"recommendation_hash":None}))
    p=rec.alternatives[0]["complex_role_graph"]
    raw.update(question=question,house={"mode":"RADICAL","radical_house":p["branches"][0]["matter_house"]},
        house_selection_source="MANUAL",house_recommendation_hash=rec.recommendation_hash,house_assistant_version=rec.assistant_version,
        include_doctrine_comparison=authors,include_house_system_comparison=houses)
    raw["semantic_metadata"]={"house_assistant":rec.model_dump(mode="json"),"open_house_operator_confirmed":True,
        "subject_mode":"SELF","questioner_perspective":"CLIENT_IS_QUERENT","proposition_type":"EVENT_OCCURRENCE"}
    if mutate:mutate(raw)
    return ChartCalculationRequest.model_validate_json(json.dumps(raw,ensure_ascii=False))

def check_actual(req,count,expected):
    result=calculate(req);assert isinstance(result,CompletedAnalysis),result
    loaded=CompletedAnalysis.model_validate_json(result.model_dump_json())
    assert analysis_sha256(loaded.analysis)==loaded.analysis_sha256
    a=loaded.analysis.model_dump(mode="json");assert a["final_judgment"] is None
    r=a["doctrine_comparison"]["contextual_judgment_v78"]
    assert r["status"]=="COMPLEX_SYMBOLIC_ASSESSED",r
    assert r["combined_comparison_winner"] is None
    if r["plan"]["logic"] in ("ALL","ANY","SEQUENCE"):
        assert r["combined_event_judgment"]==r["systems"]["REGIOMONTANUS"]["synthesis"]["event"]
    else:assert r["combined_event_judgment"] is None
    rows=r["systems"]["REGIOMONTANUS"]["branches"]
    assert len(rows)==count and [(x["binding"]["subject_house"],x["binding"]["matter_house"]) for x in rows]==expected
    for v in r["systems"].values():
        assert len(v["branches"])==count
        assert all(x["assessment"]["epoch_jd"]==a["chart"]["jd_ut"] for x in v["branches"])
        assert all(set(x["assessment"]["models"])==({"ENGINE","LILLY","FRAWLEY"} if req.include_doctrine_comparison else {"ENGINE"}) for x in v["branches"])
    assert build(a)["contextual_judgment_v78"]==r
    facts=parameter_only_payload(loaded)
    assert "PARAM:V78:CONTEXTUAL_JUDGMENT" in facts.fact_ids
    fact=next(x for x in facts.qualifying_evidence if x.fact_id=="PARAM:V78:CONTEXTUAL_JUDGMENT")
    assert fact.value["value"]["transport_house_is_not_global_matter"] is True
    cat=catalogue(facts);assert any(x["id"]=="V78_COMPLEX_SCOPE" for x in cat)
    assert any(x["id"]=="V78_REGIOMONTANUS_0_ENGINE" for x in cat)
    assert any(x["id"]=="V78_REGIOMONTANUS_1_ENGINE" for x in cat)
    assert r["revision"]=="COMPLEX_R3"
    return r
def test_recorded_benefit_study():
    row=json.loads((source()/"report.json").read_text())["cases"]["BENEFIT_STUDY"]
    g=model(row["recommendation"]["semantic_graph"]["graph"])
    r=check_actual(actual_request(g,row["spec"]["question"]),2,[(1,9),(1,10)])
    assert r["intent"]=="BENEFIT_HARM" and len(r["systems"])==3
    assert r["systems"]["REGIOMONTANUS"]["comparison"]["FRAWLEY"]["causal_direction_certified"] is False
    assert r["systems"]["REGIOMONTANUS"]["comparison"]["ENGINE"]["cross_receptions"] or r["systems"]["REGIOMONTANUS"]["comparison"]["ENGINE"]["status"]=="SHARED_SIGNIFICATOR"
    print("R2 BENEFIT_STUDY H9/H10",r["status"])
def test_same_house_options_keep_identity():
    g=model(graph(("CAREER_OFFICE","CAREER_OFFICE")))
    r=check_actual(actual_request(g,authors=False,houses=False),2,[(1,10),(1,10)])
    c=r["systems"]["REGIOMONTANUS"]["comparison"]["ENGINE"]
    assert c["status"]=="SHARED_SIGNIFICATOR" and c["winner"] is None
    assert len(c["values"])==2 and c["values"][0]["id"]!=c["values"][1]["id"]
def test_nested_real_chart():
    g=model(graph(("CAREER_OFFICE","OWN_RESOURCES"),nested=True))
    check_actual(actual_request(g,authors=False,houses=False),2,[(5,2),(5,6)])
def test_missing_acceptance_cannot_fall_back():
    req=actual_request(model(graph()),authors=False,houses=False,mutate=lambda raw:raw["semantic_metadata"].update(open_house_operator_confirmed=False))
    result=calculate(req);assert isinstance(result,CompletedAnalysis)
    a=result.analysis.model_dump(mode="json");assert a["final_judgment"] is None
    assert a["doctrine_comparison"]["contextual_judgment_v78"]["status"]=="INPUT_UNRESOLVED"
def test_medical_branch_event_rejected():
    g=model(graph(("ILLNESS","CAREER_OFFICE"),intent="EVENT"))
    with pytest.raises(ValueError):plan(g,q(g))
def test_event_branches_no_combined_outcome():
    g=model(graph(("CAREER_OFFICE","LONG_JOURNEY"),intent="EVENT"))
    r=check_actual(actual_request(g,authors=False,houses=False),2,[(1,10),(1,9)])
    assert r["branch_intent"]=="EVENT"
    assert all(x["assessment"]["models"]["ENGINE"]["event_prediction_certified"] is False for x in r["systems"]["REGIOMONTANUS"]["branches"])
def test_direction_kept_separate_from_causality():
    raw=graph(intent="BENEFIT_HARM");raw["entities"][1]["role"]="SOURCE_MATTER";raw["entities"][2]["role"]="AFFECTED_MATTER"
    g=model(raw);assert plan(g,q(g))["direction"]=={"source_id":"m0","affected_id":"m1"}


def test_two_different_nested_owners():
    raw=graph(("CAREER_OFFICE","OWN_RESOURCES"),nested=True)
    raw["entities"].append(dict(entity_id="partner",label="Партнер",kind="PERSON",role="RELATED_OWNER"))
    raw["relations"]=[r for r in raw["relations"] if r["target_id"]!="m1"]+[
        dict(source_id="q",target_id="partner",relation="HAS_SPOUSE"),
        dict(source_id="partner",target_id="m1",relation="HAS_MATTER")]
    raw["knowledge_path"]=[r for r in raw["knowledge_path"] if r["target_id"]!="m1"]+[
        dict(owner_id="q",target_id="partner",topic="PARTNER"),
        dict(owner_id="partner",target_id="m1",topic="OWN_RESOURCES")]
    g=model(raw)
    assert [(b["subject_house"],b["matter_house"]) for b in plan(g,q(g))["branches"]]==[(5,2),(7,8)]
    check_actual(actual_request(g,authors=False,houses=False),2,[(5,2),(7,8)])

def test_employee_owner_policy():
    raw=graph(("CAREER_OFFICE","OWN_RESOURCES"),nested=True)
    raw["entities"][1]["label"]="Працівник"
    raw["knowledge_path"][0]["topic"]="SERVICE"
    raw["relations"][0]["relation"]="HAS_EMPLOYEE"
    g=model(raw)
    assert [(b["subject_house"],b["matter_house"]) for b in plan(g,q(g))["branches"]]==[(6,3),(6,7)]
    raw["relations"][0]["relation"]="HAS_FATHER"
    g=model(raw)
    with pytest.raises(ValueError):plan(g,q(g))

def test_no_arbitrary_numeric_ranking():
    from services.horary.complex_role_graph_v78 import compare_axes
    a=dict(id="a",planet="Sun",positive_families=["domicile"],negative_families=[],
        unevaluated_families=[],house_class="ANGULAR",motion="DIRECT")
    b=dict(id="b",planet="Mars",positive_families=["face","term"],negative_families=["fall"],
        unevaluated_families=[],house_class="CADENT",motion="RETROGRADE")
    result=compare_axes(a,b)
    assert result["dignities"]["relation"]=="INCOMPARABLE"
    assert result["debilities"]["relation"]=="TO_STRICT_SUPERSET" and result["winner"] is None
    assert compare_axes(a,{**b,"planet":"Sun"})["status"]=="SHARED_SIGNIFICATOR"


def event_graph(logic="ALL"):
    raw=graph(("CAREER_OFFICE","OWN_RESOURCES"),intent="EVENT")
    raw["complex_logic"]=logic
    raw["complex_clauses"]=[{"target_id":"m0","intent":"EVENT","event_kind":"BEGIN"},
        {"target_id":"m1","intent":"EVENT","event_kind":"RECEIVE"}]
    if logic in ("SEQUENCE","DEPENDENCY"):raw["complex_order"]=["m0","m1"]
    return raw

@pytest.mark.parametrize("logic",["ALL","ANY","SEQUENCE","DEPENDENCY","INDEPENDENT"])
def test_operator_bindings(logic):
    g=model(event_graph(logic));p=plan(g,q(g))
    assert p["logic"]==logic
    assert [(b["intent"],b["event_kind"],b["proposition"]) for b in p["branches"]]==[
        ("EVENT","BEGIN","SUCCESS_OF_ACTION"),("EVENT","RECEIVE","PROFIT_OR_GAIN")]

@pytest.mark.parametrize("defect",["missing_clause","duplicate_clause","wrong_order","unknown_target","non_event"])
def test_complex_operator_rejects_bad_contract(defect):
    raw=event_graph("SEQUENCE")
    if defect=="missing_clause":raw["complex_clauses"]=None
    if defect=="duplicate_clause":raw["complex_clauses"][1]["target_id"]="m0"
    if defect=="wrong_order":raw["complex_order"]=["m0","m0"]
    if defect=="unknown_target":raw["complex_clauses"][1]["target_id"]="x"
    if defect=="non_event":raw["complex_clauses"][1]["intent"]="QUALITY"
    g=model(raw)
    with pytest.raises(ValueError):plan(g,q(g))

def test_real_event_composition_and_timing():
    raw=event_graph("SEQUENCE");raw["timing_intent"]="WHEN"
    r=check_actual(actual_request(model(raw),authors=False,houses=False),2,[(1,10),(1,2)])
    synth=r["combined_event_judgment"]["ENGINE"]
    assert synth["logic"]=="SEQUENCE" and len(synth["branches"])==2
    assert synth["event_prediction_certified"] is False
    assert r["timing"]["requested"]=="WHEN" and r["timing"]["real_event_date"] is None
    print("R3 REAL SEQUENCE",synth["status"],synth["timing"]["status"])

def test_real_mixed_question():
    raw=graph(("CAREER_OFFICE","OWN_RESOURCES"),intent="OTHER")
    raw["complex_clauses"]=[{"target_id":"m0","intent":"EVENT","event_kind":"BEGIN"},
        {"target_id":"m1","intent":"QUALITY","event_kind":"STATE"}]
    r=check_actual(actual_request(model(raw),authors=False,houses=False),2,[(1,10),(1,2)])
    assert r["combined_event_judgment"] is None and r["synthesis"]["event"]["ENGINE"]["logic"]=="INDEPENDENT"
    assert [row["assessment"]["intent"] for row in r["systems"]["REGIOMONTANUS"]["branches"]]==["EVENT","QUALITY"]

def test_real_comparison_criterion_shared_planet():
    raw=graph(("CAREER_OFFICE","CAREER_OFFICE"));raw["complex_axis"]="ESSENTIAL_CONDITION"
    r=check_actual(actual_request(model(raw),authors=False,houses=False),2,[(1,10),(1,10)])
    c=r["combined_symbolic_comparison"]["ENGINE"]
    assert c["selected_axis"]=="ESSENTIAL_CONDITION" and c["selected"]["preferred_id"] is None
    assert c["real_world_winner"] is None
    print("R3 SHARED OPTIONS",c["selected"]["status"])

def test_real_explicit_direction():
    raw=graph(intent="BENEFIT_HARM");raw["entities"][1]["role"]="SOURCE_MATTER";raw["entities"][2]["role"]="AFFECTED_MATTER"
    r=check_actual(actual_request(model(raw),authors=True,houses=False),2,[(1,9),(1,10)])
    for model0,x in r["synthesis"]["influence"].items():
        assert x["direction"]=={"source_id":"m0","affected_id":"m1"}
        assert x["causal_direction_certified"] is False and x["real_world_effect"] is None
    print("R3 DIRECTION",[(k,v["status"]) for k,v in r["synthesis"]["influence"].items()])

def test_old_graph_serialization_unchanged():
    raw=graph()
    g=model(raw)
    assert not any(k.startswith("complex_") for k in g.model_dump(mode="json"))
