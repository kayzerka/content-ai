from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


def _request(question, entity=None, house=1):
    return HoraryAnalysisRequest(
        question=question,
        event=EventRequest(
            datetime="2026-09-26T12:00:00+02:00",
            timezone="Europe/Berlin", latitude=51.65, longitude=6.62,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=house),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )


def test_c79_public_event_perfection_uses_canonical_role_pair():
    question = "Чи почнеться війна між Німеччиною та Росією у 2027 році?"
    entity = classify_subject_entity_v21(
        question, questioner_role="CLIENT_IS_QUERENT", armed_contact_home_side="Germany"
    )
    completed = analyze(_request(question, entity))
    assert completed.status == "COMPLETED_ANALYSIS"
    analysis = completed.analysis
    event = analysis.event_contract
    assert event["roles"][1]["entity"] == "Russia"
    assert event["roles"][2]["entity"] == "Germany"
    assert event["significators"]["querent"]["role"] == "COUNTRY_STATE"
    assert event["significators"]["quesited"]["role"] == "OPPOSING_SIDE"
    assert analysis.perfection["querent_planet"] == event["significators"]["querent"]["planet"]
    assert analysis.perfection["quesited_planet"] == event["significators"]["quesited"]["planet"]
    # WAR/public-event judgment doctrine remains fail-closed; the canonical
    # event contract is still the sole identity carried by the evidence path.
    assert analysis.final_judgment["status"] == "CANNOT_DETERMINE"
    assert analysis.final_judgment["event_id"] == event["event_id"]
    assert event["timing_event"] is None


def test_c79_direct_family_identity_remains_canonical():
    completed = analyze(_request("Чи отримаю я гроші?", house=2))
    assert completed.status == "COMPLETED_ANALYSIS"
    analysis = completed.analysis
    event = analysis.event_contract
    assert event["event_id"].startswith("HORARY_EVENT:")
    assert analysis.final_judgment is not None
    assert analysis.final_judgment.get("event_id") == event["event_id"]
    assert analysis.perfection["querent_planet"] == event["significators"]["querent"]["planet"]
    assert analysis.perfection["quesited_planet"] == event["significators"]["quesited"]["planet"]
