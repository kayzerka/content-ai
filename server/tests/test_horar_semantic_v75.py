from types import SimpleNamespace
import pytest
from services.horary.semantic_contract_v75 import context,select_legacy,CURRENT,recover_topic
from services.horary.semantic_graph_v3 import SemanticQuestionGraph

@pytest.mark.parametrize("p",["PROFIT_OR_GAIN","SUCCESS_OF_ACTION","ACQUISITION","RELATIONSHIP_UNION"])
def test_neutral_probe_cannot_replace_bound_proposition(p):
    old=SimpleNamespace(proposition_type="EVENT_OCCURRENCE")
    req=SimpleNamespace(proposition_type=p)
    assert select_legacy(old,req) is old
    with context({"intent":"EVENT","proposition":p}):
        assert select_legacy(old,req) is None
        special=SimpleNamespace(proposition_type="WAR_START")
        assert select_legacy(special,req) is special
    assert CURRENT.get() is None

def graph(matter,intent="STATE",**extra):
    return SemanticQuestionGraph(normalized_question="Synthetic V75",subject_scope="SELF",
        subject_label="querent",subject_relationship=None,matter_code=matter,matter_description=matter,
        event_kind="STATE",event_description="synthetic",knowledge_path=[],question_intent=intent,**extra)
@pytest.mark.parametrize("matter,h",[("OWNED_MOVABLE",2),("SMALL_ANIMAL",6),("LARGE_ANIMAL",12),("FRIEND_SUPPORT",11),("CHILD",5)])
def test_typed_catalogue_recovery(matter,h):
    r=recover_topic(graph(matter),1)
    assert r["composition"]["resulting_radical_house"]==h and r["authority"]=="ADVISORY_NOT_CERTIFIED"

@pytest.mark.parametrize("matter,intent",[("DEATH","EVENT"),("NO_CERTIFIED_RULE","OTHER"),("PARTNER_RESOURCES","STATE"),("CAREER","COMPARISON")])
def test_no_guessed_complex_path(matter,intent):
    with pytest.raises(ValueError):recover_topic(graph(matter,intent),1)

def test_ambiguous_path_not_recovered():
    with pytest.raises(ValueError):recover_topic(graph("SMALL_ANIMAL",ambiguity=["owner"]),1)

def test_state_not_occurrence():
    from services.horary.house_assistant import HouseAssistantRequest
    from services.horary.semantic_graph_v3 import resolve_semantic_graph
    g=graph("CHILD")
    rec=resolve_semantic_graph(g,HouseAssistantRequest(question=g.normalized_question,subject_mode="SELF",questioner_perspective="CLIENT_IS_QUERENT"))
    assert rec.house_source not in ("RADICAL","DERIVED")
    assert "GRAPH_NON_EVENT_INTENT_UNCERTIFIED" in rec.reason_codes


def test_v75_replay_actual_requests_when_present():
    import os,json
    from pathlib import Path
    from services.horary.models import ChartCalculationRequest
    from services.horary.semantic_contract_v75 import contract
    from horary_engine.houses import resolve_radical_house,resolve_turned_house
    root=Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))
    for name,p,status in [
        ("MONEY","PROFIT_OR_GAIN","BOUND_SINGLE_TARGET"),
        ("CAREER","SUCCESS_OF_ACTION","BOUND_SINGLE_TARGET"),
        ("PROPERTY","ACQUISITION","BOUND_SINGLE_TARGET"),
        ("RELATIONSHIP","RELATIONSHIP_UNION","BOUND_SINGLE_TARGET"),
        ("CHILD",None,"NON_EVENT_SYMBOLIC_ONLY"),
        ("DERIVED_PARTNER_MONEY","PROFIT_OR_GAIN","DERIVED_OWNER_SYMBOLIC_ONLY"),
        ("DERIVED_EMPLOYEE_MONEY","PROFIT_OR_GAIN","DERIVED_OWNER_SYMBOLIC_ONLY")]:
        f=root/(name+".request.json")
        if not f.exists():pytest.skip("V74 recorded requests not available")
        q=ChartCalculationRequest.model_validate_json(f.read_text())
        h=resolve_radical_house(q.house.radical_house) if q.house.mode=="RADICAL" else resolve_turned_house(q.house.reference_house,q.house.turned_house_number)
        c=contract(q,dict(q.semantic_metadata),h)
        assert c is not None and c["status"]==status and c["proposition"]==p,(name,c)
        broken=dict(q.semantic_metadata);raw=dict(broken["house_assistant"]);raw["recommendation_hash"]="0"*64;broken["house_assistant"]=raw
        assert contract(q,broken,h)["status"]=="SEMANTIC_CONTRACT_UNRESOLVED"


@pytest.mark.parametrize("name,owner,target,expected_intent,proposition",[
    ("CHILD",1,5,"STATE",None),
    ("DERIVED_PARTNER_MONEY",7,8,"EVENT","PROFIT_OR_GAIN"),
    ("DERIVED_EMPLOYEE_MONEY",6,7,"EVENT","PROFIT_OR_GAIN"),
])
def test_v752_actual_calculation_snapshot(name,owner,target,expected_intent,proposition):
    # This is deliberately the actual request -> calculate -> strict
    # snapshot -> hash -> V73 path, not just the semantic contract.
    import os
    from pathlib import Path
    from services.horary.models import ChartCalculationRequest,CompletedAnalysis,QuestionerPerspective
    from services.horary.calculation import calculate
    from services.horary.serialization import analysis_sha256
    from services.horary.universal_bridge_v73 import build
    from services.horary.judgment_readiness_v72 import _semantic_graph
    root=Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))
    f=root/(name+".request.json")
    if not f.is_file():
        if "HORAR_V75_SOURCE" in os.environ:pytest.fail("Explicit replay fixture missing: "+str(f))
        pytest.skip("V74 recorded request not available")
    req=ChartCalculationRequest.model_validate_json(f.read_text())
    result=calculate(req)
    assert isinstance(result,CompletedAnalysis),result
    loaded=CompletedAnalysis.model_validate_json(result.model_dump_json())
    a=loaded.analysis
    assert a.questioner_perspective is QuestionerPerspective.CLIENT_IS_QUERENT
    assert a.proposition_type==proposition
    assert not a.final_judgment
    assert analysis_sha256(a)==loaded.analysis_sha256
    payload=a.model_dump(mode="json")
    assert _semantic_graph(payload)["question_intent"]==expected_intent
    c=payload["semantic_metadata"]["semantic_contract_v75"]
    assert c["status"]==("NON_EVENT_SYMBOLIC_ONLY" if name=="CHILD" else "DERIVED_OWNER_SYMBOLIC_ONLY")
    u=build(payload)
    assert u["status"]!="ASSESSMENT_UNAVAILABLE",u
    assert (u["subject_house"],u["matter_house"])==(owner,target)
    if owner!=1:
        assert payload["significators"]["matter_owner"]["radical_house"]==owner
        assert payload["significators"]["querent"]["radical_house"]==1
    print("V75.2 SNAPSHOT",name,c["status"],owner,target,loaded.analysis_sha256)
