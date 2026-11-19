import json

from services.horary.adapter import analyze
import pytest
from test_horary_api import api
from services.horary.explanation import build_user_result
from services.horary.models import CompletedAnalysis, EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


QUESTION = "Чи почнеться війна Німеччини з Росією у 2028 році?"


def _request(with_entity=True):
    entity = classify_subject_entity_v21(QUESTION, armed_contact_home_side="Germany") if with_entity else None
    return HoraryAnalysisRequest(
        question=QUESTION,
        event=EventRequest(
            datetime="2026-10-05T02:03:40.518002-04:00",
            timezone="America/Detroit",
            latitude=42.3315509,
            longitude=-83.0466403,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )


def test_possessive_war_start_keeps_identity_without_question_hardcode():
    entity = classify_subject_entity_v21(QUESTION, armed_contact_home_side="Germany")
    assert entity.proposition_type == "WAR_START"
    assert entity.timing_qualifier == "2028"
    result = analyze(_request(with_entity=False))
    assert result.analysis.event_contract["proposition_family"] == "WAR_START"
    assert result.analysis.event_contract["event_type"] == "WAR_START"


def test_common_duplicated_soft_sign_typo_keeps_explicit_war_start_identity():
    entity = classify_subject_entity_v21(
        "Чи почнетьься війна Германії з Росією у 2028 році?"
    )
    assert entity.proposition_type == "WAR_START"
    assert entity.primary_subject.name == "Germany"
    assert entity.counterparty.name == "Russia"
    assert entity.timing_qualifier == "2028"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Чи нападе Росія на Німеччину у 2028 році?", "FOREIGN_ATTACK_ON_COUNTRY"),
        ("Чи буде збройне зіткнення між Німеччиною та Росією?", "ARMED_CONTACT_BETWEEN_SIDES"),
    ],
)
def test_neighboring_conflict_propositions_remain_distinct(question, expected):
    assert classify_subject_entity_v21(question).proposition_type == expected


def test_unrelated_named_states_use_same_generic_event_contract():
    entity = classify_subject_entity_v21("Чи почнеться війна Франції з Італією у 2028 році?")
    assert entity.proposition_type == "WAR_START"
    assert entity.primary_subject.name == "Франції"
    assert entity.counterparty.name.startswith("Італі")


def test_real_2028_route_and_prohibition_are_event_owned():
    result = analyze(_request())
    analysis = result.analysis
    event = analysis.event_contract
    direct = analysis.perfection["direct"]
    assert [(x["role"], x["radical_house"]) for x in event["roles"][:2]] == [
        ("COUNTRY_STATE", 10), ("OPPOSING_SIDE", 7)
    ]
    assert (event["significators"]["querent"]["planet"], event["significators"]["quesited"]["planet"]) == ("Mars", "Saturn")
    assert (direct["querent_planet"], direct["quesited_planet"]) == ("Mars", "Saturn")
    assert direct["status"] == "PROHIBITION_VERIFIED"
    assert direct["prohibition_verified"] is True
    assert analysis.final_judgment["status"] == "PREVENTED"
    assert analysis.final_judgment["valid_future_event_route"]["route_candidate_valid_before_blocker"] is True
    assert analysis.final_judgment["valid_future_event_route"]["route_admitted"] is False
    assert "DIRECT_ROUTE_PROHIBITED" in analysis.final_judgment["reason_codes"]


def test_stale_legacy_proposition_cannot_replace_structured_war_start():
    request = _request()
    request = request.model_copy(update={"proposition_type": "FOREIGN_ATTACK_ON_COUNTRY"})
    analysis = analyze(request).analysis
    assert analysis.subject_entity_v2_1.proposition_type == "WAR_START"
    assert analysis.event_contract["proposition_family"] == "WAR_START"
    assert analysis.event_contract["event_type"] == "WAR_START"
    assert analysis.final_judgment["proposition_type"] == "WAR_START"


def test_stale_request_metadata_cannot_suppress_fresh_typo_normalized_semantics():
    question = "Чи почнетьься війна Германії з Росією у 2028 році?"
    request = HoraryAnalysisRequest(
        question=question,
        event=EventRequest(
            datetime="2026-10-05T02:03:40.518002-04:00",
            timezone="America/Detroit",
            latitude=42.3315509,
            longitude=-83.0466403,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        proposition_type="FOREIGN_ATTACK_ON_COUNTRY",
    )
    analysis = analyze(request).analysis
    assert analysis.subject_entity_v2_1.proposition_type == "WAR_START"
    assert analysis.proposition_type == "WAR_START"
    assert analysis.event_contract["intent"] == "WAR_START"
    assert analysis.final_judgment["proposition_type"] == "WAR_START"


def test_moon_mercury_role_is_unresolved_because_mercury_is_not_a_state_principal():
    analysis = analyze(_request()).analysis
    moon = analysis.next_moon_contact_evidence
    assert moon["planet"] == "Mercury"
    assert moon["contacted_planet_role"] == "ROLE_UNRESOLVED"
    assert analysis.event_contract["significators"]["querent"]["planet"] == "Mars"
    assert analysis.event_contract["significators"]["quesited"]["planet"] == "Saturn"


def test_client_exposes_prevention_in_plain_language_and_keeps_details():
    result = analyze(_request())
    analysis = result.analysis
    user = build_user_result(CompletedAnalysis(analysis=analysis, analysis_sha256=result.analysis_sha256))
    assert user["answer_status"] == "PREVENTED"
    assert "блокуючий" in user["answer_summary"]
    assert "DIRECT_ROUTE_PROHIBITED" in user["technical_details"]["reason_codes"]
    assert user["deadline"]["status"] == "TIMING_UNAVAILABLE"
    assert user["deadline"]["requested_year"] == "2028"


def test_calculate_endpoint_preserves_typo_normalized_war_start_identity(api):
    client, _ = api
    question = "Чи почнетьься війна Германії з Росією у 2028 році?"
    entity = classify_subject_entity_v21(question, armed_contact_home_side="Germany")
    chart_moment = "2026-10-05T02:03:40.518002-04:00"
    payload = {
        "calculation_contract": "CHART_CALCULATION_V1",
        "question": question,
        "event": {
            "datetime": chart_moment,
            "timezone": "America/Detroit",
            "latitude": 42.3315509,
            "longitude": -83.0466403,
        },
        "house": {"mode": "RADICAL", "radical_house": 1},
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "question_understood_at": chart_moment,
        "client_name": "C87 identity test",
        "client_city": "Detroit",
        "client_country": "United States",
        "semantic_metadata": {
            "subject_entity_v2_1": entity.model_dump(mode="json"),
            "proposition_type": "WAR_START",
            "armed_contact_home_side": "Germany",
            "semantic_status": "HOUSE_BINDING_READY",
        },
    }
    response = client.post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    analysis = body["analysis"]["analysis"]
    assert analysis["proposition_type"] == "WAR_START"
    assert analysis["event_contract"]["intent"] == "WAR_START"
    assert analysis["final_judgment"]["proposition_type"] == "WAR_START"
    case = client.get(f"/api/horary/cases/{body['case_id']}")
    assert case.status_code == 200
    snapshot = json.loads(case.json()["predictions"][0]["snapshot_json"])
    assert snapshot["analysis"]["proposition_type"] == "WAR_START"


def test_calculate_endpoint_replaces_stale_legacy_identity_from_fresh_semantics(api):
    client, _ = api
    question = "Чи почнетьься війна Германії з Росією у 2028 році?"
    chart_moment = "2026-10-05T02:03:40.518002-04:00"
    payload = {
        "calculation_contract": "CHART_CALCULATION_V1",
        "question": question,
        "event": {
            "datetime": chart_moment,
            "timezone": "America/Detroit",
            "latitude": 42.3315509,
            "longitude": -83.0466403,
        },
        "house": {"mode": "RADICAL", "radical_house": 1},
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "question_understood_at": chart_moment,
        "client_name": "C87 stale identity test",
        "client_city": "Detroit",
        "client_country": "United States",
        # This is the legacy/default field observed at the divergence point.
        # The calculation boundary must re-probe the current question.
        "proposition_type": "FOREIGN_ATTACK_ON_COUNTRY",
    }
    response = client.post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]["analysis"]
    assert analysis["proposition_type"] == "WAR_START"
    assert analysis["event_contract"]["intent"] == "WAR_START"
    assert analysis["final_judgment"]["proposition_type"] == "WAR_START"
