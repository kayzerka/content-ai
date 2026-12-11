"""Production calculation with real ephemeris and independent role binding.

No provider requests, no mocks of the native engine. The date/coordinates
are a fixed astronomical regression fixture; no client names are retained.
"""
from services.horary.models import ChartCalculationRequest, CompletedAnalysis
from services.horary.calculation import calculate
from services.horary.serialization import analysis_sha256

def test_manual_derived_engine_real_chart():
    q="Чи відбудеться запланована подія для мого чоловіка у 2027 році?"
    perspective={"questioner_perspective":"CLIENT_IS_QUERENT","querent_role":"CLIENT",
        "subject_name":"Test subject","relationship":"SPOUSE","subject_base_house":7,
        "base_house_source":"EXPLICIT_BASE_HOUSE","accepted":True,"explicit":True,
        "perspective_resolved":True,"reason":"Explicit role regression fixture"}
    advisory={"source":"WITHDRAWN_RECOMMENDATION_ADVISORY_ONLY","question":q,
        "subject_house":7,"subject_mode":"OTHER_PERSON","questioner_perspective":"CLIENT_IS_QUERENT",
        "question_intent":"EVENT","matter_code":"NO_CERTIFIED_RULE","event_kind":"OCCUR","timing_intent":"WITHIN_PERIOD"}
    req=ChartCalculationRequest.model_validate({
        "question":q,"event":{"datetime":"2026-12-10T15:34:00+02:00","timezone":"Europe/Kyiv",
            "latitude":50.7069393,"longitude":30.7429533},
        "house":{"mode":"TURNED","reference_house":7,"turned_house_number":6},
        "house_selection_source":"MANUAL","include_house_system_comparison":True,
        "include_doctrine_comparison":True,"questioner_perspective":"CLIENT_IS_QUERENT",
        "subject_mode":"OTHER_PERSON","subject_perspective":perspective,
        "semantic_metadata":{"questioner_perspective":"CLIENT_IS_QUERENT",
            "subject_mode":"OTHER_PERSON","subject_perspective":perspective,
            "manual_semantic_advisory":advisory}})
    result=calculate(req)
    assert isinstance(result,CompletedAnalysis),result
    loaded=CompletedAnalysis.model_validate_json(result.model_dump_json())
    assert analysis_sha256(loaded.analysis)==loaded.analysis_sha256
    a=loaded.analysis.model_dump(mode="json")
    assert a["chart_calculation"]=="SUCCESS"
    assert a["house_resolution"]["radical_house"]==12
    c=a["semantic_metadata"]["semantic_contract_v75"]
    assert c["intent"]=="EVENT" and c["event_judgment_authorized"] is False
    assert a["significators"]["querent"]["radical_house"]==1
    assert a["significators"]["matter_owner"]["radical_house"]==7
    assert not a["perfection"] and a["final_judgment"] is None
    r=a["doctrine_comparison"]["contextual_judgment_v78"]
    assert r["status"]=="EVALUATED_WITH_EXPLICIT_SCOPE",r
    assert r["event_judgment_authorized"] is False
    m=r["modern_primary"]
    assert m["status"]=="MODERN_SOURCE_BOUNDED_EVIDENCE",m.get("reason")
    assert set(m["systems"])=={"REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"}
    # Raw event-policy slot is not the user-facing primary judgment.
    assert m["judgment"] is None
    projection=loaded.model_dump(mode="json")["primary_result"]
    assert projection["status"]=="MODERN_SOURCE_BOUNDED_JUDGMENT"
    assert projection["judgment_kind"]=="MANUAL_SYMBOLIC_CONTACT"
    assert projection["judgment"]["status"]=="CONDITIONAL"
    assert projection["judgment"]==projection["symbolic_judgment"]
    assert projection["judgment"]==m["systems"]["REGIOMONTANUS"]["PRIMARY"]["manual_pair_contact_assessment"]
    assert projection["event_judgment"] is None
    assert projection["event_prediction_certified"] is False
    for system,expected in (("REGIOMONTANUS",["Jupiter","Mars"]),
                            ("PLACIDUS",["Jupiter","Mars"]),("WHOLE_SIGN",["Jupiter","Venus"])):
        b=m["systems"][system]["PRIMARY"]
        assert b["binding"]["pair"]==expected
        assert len(b["conditions"])==10
        assert r["systems"][system]["manual_owner_route"]["subject_house"]==7
        formal=r["systems"][system]["manual_owner_route"]
        assert formal["event_house"]==12 and formal["principals"]==expected
        assert formal["event_interpretation_allowed"] is False
        if formal.get("perfection"):
            assert formal["perfection"]["quality"]["emplacement"]["querent_house"]==7
        g=m["universal_role_graph_v1"]["systems"][system]["synthesis"]["manual_contact_result_v1"]
        core=m["canonical_evidence_v3"]["systems"][system]["synthesis"]
        assert core["manual_contact_result_v1"]==g
        assert g["assessment"]==b["manual_pair_contact_assessment"]
        assert g["event_status"]=="NOT_AUTHORIZED" and core["event_evaluation_status"]=="NOT_AUTHORIZED"
        assert core["contact_evaluation_status"]=="EVALUATED"
    assert m["canonical_evidence_v3"]["primary"]["synthesis"]["manual_contact_result_v1"]["contact_status"]=="CONDITIONAL"
    assert r["manual_alternative_context"]["semantic_intent_verified"] is False


    # Exercise the actual scoped expert data producer and compact provider
    # payload without invoking the paid provider or altering its validator.
    from services.horary import modern_completion_v1 as completion
    from services.horary.modern_expert_prose import compact_payload
    from services.horary.modern_unified_expert_v1 import fixed_rows
    from services.horary.modern_evidence_core_bridge_v3 import implementation_limit_text_v81
    from services.horary.chart_explanation import parameter_only_payload
    cview=completion.build(a)
    packet=completion.scoped_packet(a,cview)
    assert packet["primary_status"]=="CONDITIONAL"
    assert implementation_limit_text_v81(packet) is None
    assert "сприятливі свідчення" in fixed_rows(packet)["ANSWER"]
    j=projection["judgment"]
    prefix="PARAM:MODERN_EXPERT:"
    assert packet["facts"][prefix+"PRIMARY_JUDGMENT"]["symbolic_judgment"]==j
    core=packet["facts"][prefix+"CANONICAL_EVIDENCE_V3"]["systems"]["REGIOMONTANUS"]["synthesis"]
    assert core["status"]=="CONDITIONAL" and core["event_policy_status"]=="IMPLEMENTATION_LIMIT"
    from services.horary.manual_symbolic_handoff_v1 import compact_witnesses
    assert core["symbolic_support"]==compact_witnesses(j["support"])
    assert [x["evidence_ids"] for x in core["symbolic_support"]]==[x["evidence_ids"] for x in j["support"]]
    assert packet["facts"][prefix+"UNIVERSAL_ROLE_GRAPH_V1"]["synthesis"]["status"]=="CONDITIONAL"
    assert packet["facts"][prefix+"SCOPED_BRANCH_0"]["judgment_status"]=="CONDITIONAL"
    provider_payload=compact_payload(parameter_only_payload(loaded),packet)
    assert provider_payload.final_judgment["status"]=="CONDITIONAL"
    fact=next(x for x in provider_payload.decisive_evidence if x.fact_id==prefix+"PRIMARY_JUDGMENT")
    assert fact.value["value"]["symbolic_judgment"]==j
    assert loaded.analysis.model_dump(mode="json")==a
