import pytest
from pydantic import ValidationError

from services.horary.house_assistant import deterministic_recommendation
from services.horary.models import HoraryAnalysisPayloadV1, HoraryAnalysisRequest
from services.horary.adapter import analyze
from test_house_assistant import api


def test_other_mode_does_not_turn_named_non_person_into_person_perspective():
    for question in (
        "Чи почнеться війна у Німеччині у 2027 році?",
        "Чи закриється ця компанія?",
    ):
        rec = deterministic_recommendation(
            question,
            questioner_perspective="CLIENT_IS_QUERENT",
            subject_mode="OTHER",
        )
        assert rec is None or "PERSPECTIVE_REQUIRED" not in rec.reason_codes


def test_other_mode_is_typed_and_cannot_carry_person_subject(horary_request):
    data = horary_request.model_dump(mode="json")
    data.update(subject_mode="OTHER", subject_perspective=None)
    parsed = HoraryAnalysisRequest.model_validate(data)
    assert parsed.subject_mode == "OTHER"
    assert parsed.subject_perspective is None
    payload = analyze(parsed).analysis
    assert payload.subject_mode == "OTHER"
    with pytest.raises(ValidationError):
        HoraryAnalysisRequest.model_validate({**data, "subject_mode": "OTHER", "subject_perspective": {
            "questioner_perspective": "CLIENT_IS_QUERENT", "querent_role": "CLIENT",
            "subject_name": "Daria", "relationship": "SPOUSE", "subject_base_house": 7,
            "accepted": True, "reason": "explicit",
        }})


def test_legacy_payload_defaults_to_self_without_rewriting_shape(horary_request):
    data = horary_request.model_dump(mode="json")
    data.pop("subject_mode", None)
    parsed_request = HoraryAnalysisRequest.model_validate(data)
    parsed = analyze(parsed_request).analysis
    assert parsed.subject_mode == "SELF"
    assert "subject_mode" not in parsed.model_dump(mode="json", exclude_defaults=True)


@pytest.mark.parametrize("question", [
    "Чи почнеться війна у Німеччині у 2027 році?",
    "Чи закриється ця компанія?",
])
def test_other_house_assistant_has_no_person_perspective_requirement(api, question):
    client, app = api

    class Provider:
        model = "test-other-subject"
        def generate(self, *, system_prompt, payload):
            return {
                "proposition_type": "EVENT_OCCURRENCE", "house_source": "AMBIGUOUS",
                "radical_house": None, "base_house": None, "turned_house": None,
                "resulting_radical_house": None, "subject_role": "non_person",
                "matter_role": "external event or organization", "confidence_class": "AMBIGUOUS",
                "reason_codes": ["MATTER_REQUIRED"], "explanation": "Потрібно уточнити предмет питання.",
                "alternatives": [], "ambiguity_notes": [], "doctrine_refs": [],
            }

    app.state.horary_house_assistant_provider = Provider()
    response = client.post("/api/horary/house-assistant", json={
        "question": question,
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "OTHER",
        "subject_perspective": None,
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert "PERSPECTIVE_REQUIRED" not in body.get("reason_codes", [])
    assert body.get("subject_perspective") is None


def test_house_assistant_rejects_legacy_querent_mode_but_accepts_canonical_self(api):
    client, _ = api
    legacy = client.post("/api/horary/house-assistant", json={
        "question": "Коли я почну заробляти онлайн?",
        "questioner_perspective": "ASTROLOGER_IS_QUERENT",
        "subject_mode": "QUERENT",
        "subject_perspective": None,
    })
    assert legacy.status_code == 422
    assert legacy.json()["code"] == "REQUEST_VALIDATION_ERROR"
    canonical = client.post("/api/horary/house-assistant", json={
        "question": "Коли я почну заробляти онлайн?",
        "questioner_perspective": "ASTROLOGER_IS_QUERENT",
        "subject_mode": "SELF",
        "subject_perspective": None,
    })
    assert canonical.status_code == 200, canonical.text


def test_provider_contract_violation_is_safe_ambiguity_not_transport_422(api):
    client, app = api

    class InvalidProvider:
        model = "invalid-outcome-provider"
        def generate(self, *, system_prompt, payload):
            return {
                "proposition_type": "EVENT_OCCURRENCE", "house_source": "AMBIGUOUS",
                "radical_house": None, "base_house": None, "turned_house": None,
                "resulting_radical_house": None, "subject_role": "non_person",
                "matter_role": "external event", "confidence_class": "AMBIGUOUS",
                "reason_codes": [], "explanation": "Так, війна точно почнеться.",
                "alternatives": [], "ambiguity_notes": [], "doctrine_refs": [],
            }

    app.state.horary_house_assistant_provider = InvalidProvider()
    response = client.post("/api/horary/house-assistant", json={
        "question": "Чи буде результат?",
        "questioner_perspective": "CLIENT_IS_QUERENT", "subject_mode": "SELF",
        "subject_perspective": None,
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["house_source"] == "AMBIGUOUS"
    assert body["resulting_radical_house"] is None
    assert "HOUSE_ASSISTANT_OUTCOME_CLAIM" in body["reason_codes"]


def test_other_subject_real_calculate_payload_persists_and_reloads(api, horary_request):
    client, _ = api
    data = horary_request.model_dump(mode="json")
    data.update({
        "question": "Чи почнеться війна у Німеччині у 2027 році?",
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "OTHER", "subject_perspective": None,
        "client_name": "Dasha", "client_city": "Kyiv", "client_country": "Ukraine",
        "question_channel": "OTHER", "is_first_asking_this_question": "UNKNOWN",
        "chart_time_source": "SERVER_NOW", "question_understood_at": None,
        "chart_input_country": "Germany", "chart_input_place": "Wesel",
        "horizon_mode": "NONE", "horizon_amount": None, "horizon_unit": None,
        "horizon_deadline": None, "lilly_timing_inputs": [], "frawley_timing_inputs": [],
        "house": {"mode": "RADICAL", "radical_house": 10},
    })
    response = client.post("/api/horary/cases/calculate", json=data)
    assert response.status_code == 200, response.text
    body = response.json()
    sha = body["analysis"]["analysis_sha256"]
    assert body["analysis"]["analysis"]["subject_mode"] == "OTHER"
    reopened = client.get(f"/api/horary/analyses/{sha}")
    assert reopened.status_code == 200
    assert reopened.json()["analysis_sha256"] == sha
    self_data = {**data, "subject_mode": "SELF"}
    self_result = client.post("/api/horary/cases/calculate", json=self_data)
    assert self_result.status_code == 200, self_result.text
    assert self_result.json()["analysis"]["analysis_sha256"] != sha
