import json,os
from pathlib import Path
import pytest
from services.horary.contextual_bridge_v78 import select_binding,summary_rows,append_view
from services.horary.models import CompletedAnalysis,ChartCalculationRequest
from services.horary.calculation import calculate
from services.horary.serialization import analysis_sha256
from services.horary.universal_bridge_v73 import build

def test_binding_does_not_infer_self():
    with pytest.raises(ValueError):select_binding({"house_resolution":{"radical_house":7}})
    a={"house_resolution":{"radical_house":8},"semantic_metadata":{"semantic_contract_v75":{
        "status":"DERIVED_OWNER_SYMBOLIC_ONLY","source":"RECOMPUTED_TYPED_GRAPH","subject_house":7,"matter_house":8}}}
    assert select_binding(a)==(7,8,True)
    a["semantic_metadata"]["semantic_contract_v75"]["matter_house"]=9
    with pytest.raises(ValueError):select_binding(a)

@pytest.mark.parametrize("name,owner,target,intent,authors,houses",[
    ("CHILD",1,5,"STATE",False,True),
    ("CAREER",1,10,"EVENT",False,True),
    ("CAREER",1,10,"EVENT",True,False),
    ("DERIVED_PARTNER_MONEY",7,8,"EVENT",False,True),
    ("CHILD",1,5,"STATE",True,True),
    ("CHILD",1,5,"STATE",False,False),
    ("DERIVED_EMPLOYEE_MONEY",6,7,"EVENT",True,True),
])
def test_actual_v78_new_archive(name,owner,target,intent,authors,houses):
    f=Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))/(name+".request.json")
    if not f.exists():
        if "HORAR_V75_SOURCE" in os.environ:pytest.fail("Missing "+str(f))
        pytest.skip("Recorded V74 request unavailable")
    req=ChartCalculationRequest.model_validate_json(f.read_text())
    req=req.model_copy(update={"include_doctrine_comparison":authors,"include_house_system_comparison":houses})
    result=calculate(req)
    assert isinstance(result,CompletedAnalysis),result
    loaded=CompletedAnalysis.model_validate_json(result.model_dump_json())
    assert analysis_sha256(loaded.analysis)==loaded.analysis_sha256
    a=loaded.analysis.model_dump(mode="json")
    r=a["doctrine_comparison"]["contextual_judgment_v78"]
    assert r["status"]=="EVALUATED_WITH_EXPLICIT_SCOPE",r
    assert (r["owner"],r["target"],r["intent"])==(owner,target,intent)
    assert r["models"]["ENGINE"]==r["systems"]["REGIOMONTANUS"]["models"]["ENGINE"]
    assert not r["event_prediction_certified"]
    # HORAR_MODERN_V78_LIVE_REGRESSION_R3
    expected_systems={"REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"} if houses else {"REGIOMONTANUS"}
    profile=a["doctrine_comparison"]["profile_evidence_v31"]
    assert profile["status"]=="DIAGNOSTIC_ONLY",profile
    assert set(profile["systems"])==expected_systems
    modern=r["modern_primary"]
    assert modern["primary_model"]=="MODERN_10"
    assert modern["status"] in ("MODERN_SOURCE_BOUNDED_EVIDENCE","MODERN_SOURCE_BOUNDED_JUDGMENT"),modern
    assert set(modern["systems"])==expected_systems
    for system in expected_systems:
        branch=modern["systems"][system]["PRIMARY"]
        assert branch["engine_id"]=="MODERN_10" and len(branch["conditions"])==10
        rulers=profile["systems"][system]["candidate_house_rulers"]
        assert branch["binding"]["pair"]==[rulers[owner-1],rulers[target-1]]
        assert branch["terminal_authority"] is False
    assert set(r["systems"])==({"REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"} if req.include_house_system_comparison else {"REGIOMONTANUS"})
    if intent=="STATE":assert r["models"]["ENGINE"]["status"] in ("DETERMINATE","MIXED")
    view=build(a)
    assert view["contextual_judgment_v78"]==r
    assert view["primary_model"]=="MODERN_10"
    assert any(s["authority"]=="TRADITIONAL_ALTERNATIVE_NOT_PRIMARY" for s in view["sections"])
    from services.horary.chart_explanation import parameter_only_payload
    from services.horary.comparison_context_v71 import catalogue
    payload=parameter_only_payload(loaded)
    assert "PARAM:V78:CONTEXTUAL_JUDGMENT" in payload.fact_ids
    rows=catalogue(payload)
    assert any(x["id"]=="V78_ENGINE" and x["required"] for x in rows)
    assert set(r["models"])==({"ENGINE","LILLY","FRAWLEY"} if authors else {"ENGINE"})
    if houses and name in ("CHILD","DERIVED_PARTNER_MONEY","DERIVED_EMPLOYEE_MONEY"):
        assert a["house_system_comparison"]["status"]=="NOT_EVALUATED"
        values={x.fact_id:x.value for x in (*payload.decisive_evidence,*payload.qualifying_evidence)}
        legacy=values["PARAM:V70:HOUSE_CONTEXT"]["value"]
        assert legacy["status"]=="NOT_EVALUATED" and legacy["systems"]=={} and legacy["verdicts"]=={}
        assert "HOUSES_NOT_EVALUATED" in {x["id"] for x in rows}
        assert "HOUSES_STATUS" not in {x["id"] for x in rows}
        assert {x["id"] for x in rows}>={"V78_REGIOMONTANUS","V78_PLACIDUS","V78_WHOLE_SIGN"}
    elif not houses:
        assert "PARAM:V70:HOUSE_CONTEXT" not in payload.fact_ids
    if authors:
        assert {"V78_LILLY","V78_FRAWLEY"}<={x["id"] for x in rows}
        if name=="CAREER":
            frawley=r["models"]["FRAWLEY"]
            lunar=frawley["lunar_channel"]
            assert lunar["pair"]==["Moon","Sun"] and lunar["same_matter_binding"]
            assert lunar["search_policy"]=="NEXT_LUNAR_CONTACT_WITHIN_CURRENT_SIGN"
            assert lunar["no_cross_binding_merge"] and lunar["weaker_than_primary"]
            assert lunar["next_contact"] is not None
            assert lunar["next_contact"]["route"][:2]!=["Moon","Sun"]
            assert lunar["judgment"]["reason"]=="NO_IMMEDIATE_SAME_SIGN_LUNAR_CONTACT_TO_MATTER"
        if name=="DERIVED_EMPLOYEE_MONEY":
            frawley=r["models"]["FRAWLEY"]
            assert "lunar_channel" not in frawley
            assert frawley["pair"]==["Mercury","Moon"],frawley
            assert isinstance(frawley["direct"],list) and isinstance(frawley["indirect"],list)
    # Exercise exact V71 selection contract without spending provider quota.
    from services.horary.comparison_context_v71 import (sections_for,generate_checked,
        complex_grounding,_complex_clauses,validate_complex_prose)
    chosen=[x["id"] for x in rows if x["required"]]
    value=complex_grounding(payload)
    assert value["primary_model"]=="MODERN_10"
    clauses=_complex_clauses(value)
    blocked=modern.get("consultation_gate",{}).get("blocked") is True
    if blocked:
        assert set(clauses)=={"MODERN_VOC_STOP"}
        expected=clauses["MODERN_VOC_STOP"]
    else:
        assert any(k.startswith("REGIOMONTANUS_MODERN_PRIMARY_") for k in clauses),clauses
        assert all(k=="MODERN_PRIMARY_SCOPE" or k.startswith("REGIOMONTANUS_MODERN_") for k in clauses)
        expected=next(v for k,v in clauses.items() if k.startswith("REGIOMONTANUS_MODERN_PRIMARY_"))
    class Provider:
        def generate(self,**kwargs):
            assert not blocked,"VOC STOP must bypass the provider"
            return {"text":expected,"cited_fact_ids":["PARAM:V78:CONTEXTUAL_JUDGMENT"],"comparison_ids":chosen}
    text,ids,sections=generate_checked(Provider(),"fixture",payload,
        lambda raw,p:(raw["text"],raw["cited_fact_ids"]))
    assert sections==sections_for(rows,chosen)
    assert text==expected
    forged={"text":"canonical fixture","cited_fact_ids":["PARAM:V78:CONTEXTUAL_JUDGMENT"],"comparison_ids":chosen}
    with pytest.raises(ValueError,match="non-archive claims"):
        validate_complex_prose(forged,payload,value)
    assert "PARAM:V78:CONTEXTUAL_JUDGMENT" in ids
    print("V78 ACTUAL",name,r["models"]["ENGINE"]["status"],r["models"]["ENGINE"]["reason"])

def test_no_report_does_not_mutate_archive_view():
    r={"sections":[]}
    assert append_view(r,{"doctrine_comparison":{}})==r


@pytest.mark.parametrize("reason",["NON_EVENT_SYMBOLIC_ONLY","DERIVED_OWNER_SYMBOLIC_ONLY",
    "FUTURE_EXPLICIT_LIMIT"])
def test_withheld_legacy_comparison_preserves_reason(reason):
    from services.horary.comparison_context_v70 import house_context
    c={"primary_system":"REGIOMONTANUS","systems":{},"status":"NOT_EVALUATED",
        "judgment_comparison":"NOT_APPLICABLE_TO_SYMBOLIC_ONLY","reason":reason}
    original=json.dumps(c,sort_keys=True)
    r=house_context(c)
    assert r["status"]=="NOT_EVALUATED" and r["reason"]==reason
    assert r["systems"]==r["verdicts"]=={}
    assert json.dumps(c,sort_keys=True)==original

@pytest.mark.parametrize("bad",[
    {"primary_system":"REGIOMONTANUS","systems":{}},
    {"primary_system":"REGIOMONTANUS","systems":{},"status":"NOT_EVALUATED"},
    {"primary_system":"REGIOMONTANUS","systems":{"REGIOMONTANUS":{}},"status":"NOT_EVALUATED","reason":"invalid"},
    {"primary_system":"PLACIDUS","systems":{},"status":"NOT_EVALUATED","reason":"invalid"},
])
def test_malformed_comparison_is_not_passed_as_withheld(bad):
    from services.horary.comparison_context_v70 import house_context
    with pytest.raises(ValueError):house_context(bad)


@pytest.mark.parametrize("case,expected",[
    ("SMALL_ANIMAL",6),("LARGE_ANIMAL",12),("FRIEND_SUPPORT",11),
])
def test_actual_empty_typed_catalogue_path_recovery(case,expected):
    from services.horary.semantic_graph_v3 import SemanticQuestionGraph,resolve_semantic_graph
    from services.horary.house_assistant import HouseAssistantRequest
    root=Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))
    f=root/"report.json"
    if not f.exists():
        if "HORAR_V75_SOURCE" in os.environ:pytest.fail("Missing "+str(f))
        pytest.skip("Recorded V74 graph unavailable")
    row=json.loads(f.read_text())["cases"][case]
    raw=row["recommendation"]["semantic_graph"]["graph"]
    assert raw["knowledge_path"]==[] and not raw["ambiguity"]
    g=SemanticQuestionGraph.model_validate_json(json.dumps(raw,ensure_ascii=False))
    result=resolve_semantic_graph(g,HouseAssistantRequest(question=row["spec"]["question"],
        subject_mode="SELF",questioner_perspective="CLIENT_IS_QUERENT"))
    assert result.house_source=="UNSUPPORTED"  # historical advisory, not certified event
    matches=[p for p in result.alternatives if p.get("id")=="OPEN_HOUSE_ADVISORY_V1"]
    assert len(matches)==1,matches
    p=matches[0]
    assert p["resulting_radical_house"]==expected and p["topic_code"]==case
    assert p["status"]=="ADVISORY_NOT_CERTIFIED"
    assert p["knowledge_resolution"]["resolved_matter_code"]==case
    print("V78 R1 TOPIC",case,expected,p["status"])

def test_medical_event_never_uses_legacy_yes():
    f=Path(os.environ.get("HORAR_V75_SOURCE","/tmp/horar_v74_audit"))/"PREGNANCY.request.json"
    if not f.exists():
        if "HORAR_V75_SOURCE" in os.environ:pytest.fail("Missing "+str(f))
        pytest.skip("Recorded V74 request unavailable")
    req=ChartCalculationRequest.model_validate_json(f.read_text())
    req=req.model_copy(update={"include_doctrine_comparison":True,"include_house_system_comparison":True})
    result=calculate(req)
    assert isinstance(result,CompletedAnalysis),result
    loaded=CompletedAnalysis.model_validate_json(result.model_dump_json())
    a=loaded.analysis.model_dump(mode="json")
    assert a.get("final_judgment") is None
    assert a["semantic_metadata"]["semantic_contract_v75"]["status"]=="MEDICAL_SYMBOLIC_ONLY"
    assert not a["capabilities"]["final_judgment"]
    assert a["timing_answer"]["status"]!="TIMING_CERTIFIED"
    assert analysis_sha256(loaded.analysis)==loaded.analysis_sha256
    r=a["doctrine_comparison"]["contextual_judgment_v78"]
    assert r["revision"]=="EVIDENCE_R1" and r["status"]=="EVALUATED_WITH_EXPLICIT_SCOPE",r
    assert all(m["symbolic_outcome"] is None for m in r["models"].values())
    assert r["models"]["ENGINE"]["policy_boundary"] is True
    print("V78 R1 MEDICAL_SCOPE",r["scope"])

def test_non_event_fact_explains_actual_condition():
    from services.horary.contextual_bridge_v78 import summary_rows
    report={"intent":"STATE","models":{"LILLY":{"status":"DETERMINATE","reason":"TRADITIONAL_DESCRIPTIVE_CONDITION",
        "symbolic_outcome":"LESSER_OWN_DIGNITY_OBSERVED","pair":["Sun","Venus"],"conditions":{
            "matter":{"planet":"Venus","positive_families":["face"],"negative_families":["detriment"],
                "occupied_house":4,"house_class":"ANGULAR","motion":"DIRECT"}}}}}
    row=summary_rows(report)[0]
    assert "Венера" in row["text"] and "фас" in row["text"] and "вигнання" in row["text"]
    assert "H4" in row["text"] and "не підтверджений реальний стан" in row["text"]
