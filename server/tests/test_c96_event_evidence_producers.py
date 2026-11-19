from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


def _run(question, moment):
    entity = classify_subject_entity_v21(question)
    return analyze(HoraryAnalysisRequest(
        question=question,
        event=EventRequest(datetime=moment, timezone="America/Detroit", latitude=42.3315509, longitude=-83.0466403),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )).analysis


def test_route_exhaustion_marks_positive_fields_not_required_without_fabrication():
    judgment = _run(
        "Чи почнетьься війна Германії з Росією у 2027 році?",
        "2026-10-05T04:09:57.345417-04:00",
    ).final_judgment
    assert judgment["status"] == "NOT_SHOWN"
    producers = judgment["event_evidence_producers"]
    assert all(item["applicability"] == "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION" for item in producers.values())
    assert judgment["applicable_missing_requirements"] == []
    assert producers["EXISTING_CONFLICT_STATE"]["value"] == "UNKNOWN"
    assert producers["COMMENCEMENT_EVIDENCE"]["producer_status"] == "NO_CERTIFIED_INDEPENDENT_PRODUCER"


def test_admitted_route_keeps_positive_producer_requirements_applicable():
    judgment = _run(
        "Чи почнетьься війна Германії з Росією у 2028 році?",
        "2026-10-05T02:03:40.518002-04:00",
    ).final_judgment
    assert judgment["status"] == "PREVENTED"
    producers = judgment["event_evidence_producers"]
    assert all(item["applicability"] == "REQUIRED_FOR_ADMITTED_ROUTE" for item in producers.values())

