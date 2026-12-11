"""Coverage, abstention and actual archived financial regression."""
import json,os,copy
from pathlib import Path
import pytest
from services.horary.judgment_readiness_v72 import evaluate,coverage_manifest,profile_for,PROFILES

def fixture(prop="EVENT_OCCURRENCE",status="INDETERMINATE",reasons=("NO_VERIFIED_TERMINAL_OUTCOME",),house=2):
    return {"proposition_type":prop,"chart":{"planets":{p:{"longitude":0} for p in
        ("Sun","Moon","Mercury","Venus","Mars","Jupiter","Saturn")},"cusps":list(range(0,360,30))},
        "house_resolution":{"radical_house":house,"source":"RADICAL"},
        "significators":{"querent":{"planet":"Sun"},"quesited":{"planet":"Mercury"}},
        "final_judgment":{"status":status,"reason_codes":list(reasons)},
        "perfection":{"perfection_of_matter":{"status":"NOT_EVALUABLE",
            "direct":{"mechanism_id":"DIRECT:fixture","status":"NOT_EVALUABLE",
                      "unresolved_gates":["DIRECT_PERFECTION_NOT_CLOSED"]},
            "translations":[],"collections":[]}}}

@pytest.mark.parametrize("h",range(1,13))
@pytest.mark.parametrize("p",sorted(PROFILES))
def test_all_houses_all_proposition_profiles(h,p):
    a=fixture(prop=p,house=h)
    original=copy.deepcopy(a)
    r=evaluate(a)
    assert a==original
    assert r["house_resolution"]["radical_house"]==h
    assert r["canonical_status"]=="INDETERMINATE"
    assert r["manual_review_required"] and not r["complete_doctrine_certified"]
    assert r["readiness"] in ("IMPLEMENTATION_LIMIT","UNRESOLVED_WITH_PARTIAL_COVERAGE")
    assert not r["canonical_judgment_changed"]

@pytest.mark.parametrize("intent",["ADVISABILITY","BENEFIT_HARM","QUALITY","COMPARISON","STATE","OTHER"])
def test_non_event_not_upgraded_to_occurrence(intent):
    a=fixture(status="YES",reasons=("VERIFIED_PERFECTION_WITHOUT_INTERFERENCE",))
    a["semantic_metadata"]={"semantic_graph_v3":{"schema_version":"HORAR_SEMANTIC_QUESTION_GRAPH_V3","question_intent":intent}}
    r=evaluate(a)
    assert r["readiness"]=="IMPLEMENTATION_LIMIT" and r["manual_review_required"]
    assert r["canonical_status"]=="YES"

def test_distinct_implementation_input_conflict_and_data_failure():
    a=fixture(prop="PROFIT_OR_GAIN")
    assert evaluate(a)["readiness"]=="IMPLEMENTATION_LIMIT"
    a=fixture(reasons=("EVENT_SPECIFIC_DOCTRINE_NOT_CERTIFIED",))
    assert evaluate(a)["readiness"]=="IMPLEMENTATION_LIMIT"
    a=fixture(status="MIXED",reasons=("VERIFIED_PERFECTION_AND_INTERFERENCE",))
    assert evaluate(a)["readiness"]=="CONFLICTING_CERTIFIED_EVIDENCE"
    a=fixture(status="YES",reasons=("VERIFIED_PERFECTION_WITHOUT_INTERFERENCE",))
    assert evaluate(a)["readiness"]=="RESULT_WITHIN_IMPLEMENTED_POLICY"
    a=fixture()
    assert evaluate(a)["readiness"]=="UNRESOLVED_WITH_PARTIAL_COVERAGE"
    a["subject_mode"]="OTHER_PERSON"
    assert evaluate(a)["readiness"]=="INPUT_OR_BINDING_REQUIRED"
    del a["chart"]
    assert evaluate(a)["readiness"]=="CALCULATION_OR_DATA_ERROR"

def test_installed_taxonomy_manifest():
    m=coverage_manifest()
    assert len(m["houses"])==12 and "MONEY" in m["matters"]
    assert "EVENT" in m["intents"] and "QUALITY" in m["intents"]
    assert "RECOVERY" in m["proposition_profiles"] and "COMPANY_PAYMENT" in m["proposition_profiles"]
    assert profile_for("UNKNOWN_FUTURE_TYPE",None)=="UNKNOWN_PROPOSITION_POLICY"
    print("V72 COVERAGE",json.dumps(m,ensure_ascii=False))

def test_real_saved_v71_chart():
    path=os.getenv("HORAR_V72_ARCHIVE")
    if not path:pytest.skip("Set HORAR_V72_ARCHIVE to actual BOTH_archive.json")
    envelope=json.loads(Path(path).read_text())
    a=envelope["analysis"];before=copy.deepcopy(a)
    r=evaluate(a)
    assert a==before
    assert r["proposition_type"]=="PROFIT_OR_GAIN"
    assert r["readiness"]=="IMPLEMENTATION_LIMIT"
    assert r["canonical_status"]=="INDETERMINATE"
    assert r["manual_review_required"]
    for author in ("lilly","frawley"):
        assert r["author_models"][author]["coverage"]=="AUTHOR_PROPOSITION_POLICY_GAP"
    print("V72 REAL ARCHIVE",json.dumps({k:v for k,v in r.items() if k not in ("review_evidence","mechanism_routes")},ensure_ascii=False))


def test_actual_browser_recommendation_envelope_and_unknown_matter():
    a=fixture(status="YES",reasons=("VERIFIED_PERFECTION_WITHOUT_INTERFERENCE",))
    a["semantic_metadata"]={"house_assistant":{"semantic_graph":{"graph":{
        "schema_version":"HORAR_SEMANTIC_QUESTION_GRAPH_V3","question_intent":"QUALITY",
        "matter_code":"CAREER"}}}}
    r=evaluate(a)
    assert r["question_intent"]=="QUALITY" and r["matter_code"]=="CAREER"
    assert r["readiness"]=="IMPLEMENTATION_LIMIT" and r["manual_review_required"]
    a=fixture()
    a["semantic_metadata"]={"house_assistant":{"semantic_graph":{"graph":{
        "schema_version":"HORAR_SEMANTIC_QUESTION_GRAPH_V3","question_intent":"EVENT",
        "matter_code":"NO_CERTIFIED_RULE"}}}}
    r=evaluate(a)
    assert "SEMANTIC:NO_CERTIFIED_MATTER_RULE" in r["implementation_gaps"]
    assert r["readiness"]=="IMPLEMENTATION_LIMIT"

def test_code_gap_and_conflict_preserved_independently():
    a=fixture(prop="PROFIT_OR_GAIN",status="MIXED",
        reasons=("VERIFIED_PERFECTION_AND_INTERFERENCE",))
    r=evaluate(a)
    assert r["readiness"]=="IMPLEMENTATION_LIMIT" and r["conflicting_verified_evidence"]
