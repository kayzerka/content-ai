from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from services.horary.war_start import build_c101_event_topology
from services.horary.adapter import analyze


def test_topology_requires_search_completeness():
    direct = {"direct_perfection_verified": True, "applying_state": "APPLYING"}
    assert build_c101_event_topology(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=(), collection_evidence=(), search_complete=False,
    )["topology"] == "UNKNOWN"
    assert build_c101_event_topology(
        proposition_type="WAR_START", direct_evidence=direct,
        translation_evidence=(), collection_evidence=(), search_complete=True,
    )["topology"] == "SINGLE_BOUNDED_EVENT"


def test_structured_context_is_optional_and_unknown_when_omitted():
    q = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(q)
    request = HoraryAnalysisRequest(
        question=q,
        event=EventRequest(datetime="2026-10-05T04:09:57.345417-04:00", timezone="America/Detroit", latitude=42.3315509, longitude=-83.0466403),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        subject_entity_v2_1=entity,
    )
    assert request.existing_conflict_state == "UNKNOWN"
    assert request.negotiation_context == "UNKNOWN"
    assert analyze(request).analysis.final_judgment["status"] == "NOT_SHOWN"


def test_negotiation_context_is_transport_only_and_does_not_create_route():
    q = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(q)
    request = HoraryAnalysisRequest(
        question=q,
        event=EventRequest(datetime="2026-10-05T04:09:57.345417-04:00", timezone="America/Detroit", latitude=42.3315509, longitude=-83.0466403),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        subject_entity_v2_1=entity,
        negotiation_context="NEGOTIATION_ABSENT",
        existing_conflict_state="NO_KNOWN_EXISTING_CONFLICT",
    )
    assert analyze(request).analysis.final_judgment["status"] == "NOT_SHOWN"

