from pydantic import ValidationError
from test_horary_api import api

from services.horary.models import ChartCalculationRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


def _payload(horary_request):
    payload = horary_request.model_dump(mode="json")
    payload.update(
        question="чи почнеться війна у Германії у 2027 році?",
        clarified_question="Чи нападе Росія на Німеччину у 2027 році?",
        proposition_type="FOREIGN_ATTACK_ON_COUNTRY",
        questioner_perspective="ASTROLOGER_IS_QUERENT",
        subject_mode="OTHER",
        house_selection_source="AI_RECOMMENDED_ACCEPTED",
        timing_requested=True,
        horizon_mode="DEADLINE",
        horizon_deadline="2027-12-31T22:59:59.000Z",
        client_name="Clarification contract test",
        client_city="Wesel",
        client_country="Germany",
        question_understood_at=payload["event"]["datetime"],
        subject_entity_v2_1=classify_subject_entity_v21(
            "Чи нападе Росія на Німеччину у 2027 році?"
        ).model_dump(mode="json"),
    )
    payload.pop("house", None)
    return payload


def test_browser_multirole_payload_reproduces_missing_house_validation(horary_request):
    payload = _payload(horary_request)
    try:
        ChartCalculationRequest.model_validate(payload)
    except ValidationError as exc:
        errors = exc.errors()
    else:  # pragma: no cover - this is the pre-fix regression assertion
        raise AssertionError("the browser payload unexpectedly contained a house")

    assert errors[0]["loc"] == ("house",)
    assert errors[0]["type"] == "missing"
    assert errors[0]["msg"] == "Field required"


def test_clarified_multirole_payload_validates_with_accepted_form_shape(horary_request):
    payload = _payload(horary_request)
    payload["house"] = {
        "mode": "TURNED",
        "reference_house": 10,
        "turned_house_number": 7,
    }
    request = ChartCalculationRequest.model_validate(payload)
    assert request.house.mode == "TURNED"
    assert request.subject_entity_v2_1 is None
    assert request.semantic_metadata["proposition_type"] == "FOREIGN_ATTACK_ON_COUNTRY"
    assert request.semantic_metadata["subject_entity_v2_1"]["proposition_type"] == "FOREIGN_ATTACK_ON_COUNTRY"


def test_clarified_multirole_calculate_reaches_engine(api, horary_request):
    client, _ = api
    payload = _payload(horary_request)
    payload["house"] = {
        "mode": "TURNED",
        "reference_house": 10,
        "turned_house_number": 7,
    }
    response = client.post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SAVED_CALCULATION"
    analysis = body["analysis"]["analysis"]
    assert analysis["semantic_metadata"]["subject_entity_v2_1"]["proposition_type"] == "FOREIGN_ATTACK_ON_COUNTRY"
    # An uncertified public-event proposition must still expose the chart
    # evidence produced by the deterministic engine.
    assert analysis["doctrine_status"] == "UNRESOLVED"
    assert analysis["significators"]["querent"]["planet"]
    assert analysis["significators"]["quesited"]["planet"]
    assert "verified_mechanisms" in analysis["perfection_summary"]
    assert analysis["final_judgment"]["status"] == "CANNOT_DETERMINE"
    assert analysis["final_judgment"]["reason_codes"] == ["JUDGMENT_DOCTRINE_MISSING"]
    assert analysis["final_judgment"]["event_id"] == analysis["event_contract"]["event_id"]
    assert analysis["timing_answer"]["status"] != "TIMING_CERTIFIED"
