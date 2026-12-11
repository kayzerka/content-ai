
from types import SimpleNamespace
import pytest
from services.horary.route_authority_v37 import (gate,owned,author_review,safe_author_records,
    safe_comparison,contact_motion,engine_evidence)
from services.horary.chart_explanation import enrich_payload,chart_summary
from services.horary.explanation import build_grounding_payload
from test_horar_context_evidence_v14 import result

def event():
    return {"event_id":"E","event_type":"PROFIT_OR_GAIN","selected_perfection_route":"DIRECT_PERFECTION",
        "timing_distance_source":"DIRECT_PERFECTION","timing_allowed":True,"timing_eligible":True,
        "judgment_status":"EVENT_PERFECTS","perfection_status":"DIRECT_PERFECTION_VERIFIED",
        "perfection_candidate":{"route_id":"R"},"blockers":[],
        "timing_context":{"raw_timing_evidence":{"route_id":"R","status":"TIMING_INPUT_READY",
            "querent":"Mars","quesited":"Venus","applying_planet":"Mars"}}}

def record(**changes):
    return {"source_event_id":"E","timing_event_id":"TIMING:E:DIRECT_PERFECTION","route_id":"R",
        "mechanism":"DIRECT","status":"LILLY_TIMING_CERTIFIED","symbolic_value":3.0,"symbolic_unit":"WEEKS",
        "calendar_projection":{"window_start_local":"2026-01-01"},**changes}

def test_positive_route_and_uncertified_generic_unit_are_separate():
    e=event()
    v=gate(e,{"status":"TIMING_NOT_ELIGIBLE"},None,"CERTIFIED_EVENT_ROUTE")
    assert v["event_eligible"] and v["blocking_reasons"]==["CANONICAL_SYMBOLIC_UNIT_OR_INTENT_NOT_CERTIFIED"]
    assert owned(e,record(),require_mechanism=True)
    r=author_review({"cusps":[float(i*30) for i in range(12)],"planets":{"Mars":{"longitude":5.}}},
        e,{"status":"TIMING_NOT_ELIGIBLE"},{"lilly":[record()],"frawley":[]},
        kind=None,proposition="PROFIT_OR_GAIN",intent="WHEN")
    assert r["authors"]["LILLY"]["certified_author_result_present"]
    assert not r["calendar_window_created"] and not r["event_authority_changed"]
    assert r["status"]=="ADMITTED_DIRECT_ROUTE_AUTHOR_REVIEW"

@pytest.mark.parametrize("changes,expected",[
    ({"selected_perfection_route":None},"NO_SELECTED_PERFECTION_ROUTE"),
    ({"selected_perfection_route":"TRANSLATION_OF_LIGHT"},"INDIRECT_TIMING_DOCTRINE_UNRESOLVED"),
    ({"timing_context":{"raw_timing_evidence":{"status":"NOT_READY"}}},"RAW_TIMING_EVIDENCE_NOT_READY"),
    ({"judgment_status":"INDETERMINATE"},"EVENT_JUDGMENT_NOT_CERTIFIED"),
    ({"blockers":["PROHIBITION"]},"TERMINAL_BLOCKER_PRESENT")])
def test_reason_is_not_category_ban(changes,expected):
    e={**event(),**changes,"timing_allowed":False,"timing_eligible":False}
    r=gate(e,{"status":"TIMING_NOT_ELIGIBLE"},None,"PROPOSITION_TIMING_NOT_ALLOWED")
    assert expected in r["blocking_reasons"] and not r["category_prohibition_inferred"]
    assert not owned(e,record())

@pytest.mark.parametrize("changes",[{"route_id":"OTHER"},{"source_event_id":"OTHER"},
    {"timing_event_id":"OTHER"},{"mechanism":"TRANSLATION"}])
def test_unowned_author_result_has_no_prediction_fields(changes):
    original=record(**changes)
    clean=safe_author_records(event(),{"lilly":[original],"frawley":[]},"WHEN")["lilly"][0]
    assert clean["status"]=="TIMING_EVIDENCE_NOT_ADMITTED"
    assert "calendar_projection" not in clean and "symbolic_value" not in clean
    assert original["symbolic_value"]==3.0

def test_admitted_author_result_preserved_and_duration_not_reused():
    original=record()
    assert safe_author_records(event(),{"lilly":[original]},"WHEN")["lilly"][0]==original
    assert "symbolic_value" not in safe_author_records(event(),{"lilly":[original]},"DURATION")["lilly"][0]

def test_duplicate_author_results_cannot_overwrite_same_grounding_id():
    rows=[record(),record(symbolic_value=6.)]
    clean=safe_author_records(event(),{"lilly":rows},"WHEN")["lilly"]
    assert all(r["status"]=="TIMING_EVIDENCE_NOT_ADMITTED" and "symbolic_value" not in r for r in clean)
    assert rows[0]["symbolic_value"]==3. and rows[1]["symbolic_value"]==6.

def test_contact_motion_retrograde_and_degenerate():
    r=contact_motion([{"pair":["Mars","Venus"],"aspect":"SEXTILE","t":1.,
                       "speeds":{"Mars":-.4,"Venus":.8}},
                      {"pair":["Mars","Venus"],"aspect":"SQUARE","t":2.,
                       "speeds":{"Mars":-.4,"Venus":-.4}}])
    assert r[0]["opposite_motion"] and r[0]["relative_speed_deg_per_day"]==pytest.approx(-1.2)
    assert r[1]["both_retrograde"] and r[1]["root_geometry"]=="RELATIVE_MOTION_DEGENERATE"
    assert all(x["applicant_authority"]=="CONTEXT_REQUIRED_NOT_INFERRED_FROM_SPEED_ALONE" for x in r)

def test_legacy_payload_without_timing_fields_checks_only_timing_claims():
    from services.horary.explanation_claims import _validate_timing_request_claim
    calls=[]
    def require(ok,predicate,sentence):
        calls.append(ok)
    def scalar(*args):
        return lambda *args:False
    legacy=SimpleNamespace(timing_system_results={})
    _validate_timing_request_claim("Кверент — Сатурн.",legacy,require,scalar)
    assert calls==[]
    _validate_timing_request_claim("Строк не запитувався.",legacy,require,scalar)
    assert calls==[False]
    calls.clear()
    for code in ("TIMING_CERTIFIED","LILLY_TIMING_CERTIFIED","FRAWLEY_TIMING_CERTIFIED"):
        calls.clear()
        _validate_timing_request_claim(code,legacy,require,scalar)
        assert calls==[False]
    calls.clear()
    requested=SimpleNamespace(timing_answer={"status":"TIMING_NOT_ELIGIBLE"},timing_intent="WHEN")
    _validate_timing_request_claim("Строк не запитувався.",requested,require,scalar)
    assert calls==[False]

def test_actual_control_snapshot_and_authority(result):
    a=result.analysis;c=a.doctrine_comparison
    g=c["timing_admission_v33"]
    assert g["schema_version"]=="HORAR_TIMING_ADMISSION_V33" and not g["authority_changed"]
    assert g["blocking_reasons"] and a.timing_answer["status"]=="TIMING_NOT_ELIGIBLE"
    assert c["author_timing_v34"]["status"]=="SPECIAL_EVENT_RULE_NOT_EXTENDED"
    r=c["frawley_chronology_v30"]
    assert r["status"]=="BOUNDED_CHRONOLOGY_EVALUATED"
    assert "contact_motion_v35" in r and len(r["contact_motion_v35"])==r["root_count_all_pairs"]
    p=enrich_payload(result,build_grounding_payload(result))
    assert "PARAM:TIMING_ADMISSION_V33" in p.fact_ids
    assert not any(x.startswith("TIMING:") and x.endswith((":WINDOW",":DURATION")) for x in p.fact_ids)
    v=chart_summary(result)["chart_interpretation"]
    assert v["timing_admission_v33"]==g
    assert all(x["origin"]=="ENGINE_FACT" for x in v["engine_evidence_v36"])
