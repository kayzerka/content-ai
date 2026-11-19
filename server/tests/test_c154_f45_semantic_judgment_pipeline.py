"""C154-F45 end-to-end semantic → judgment → timing bridge."""

from services.horary.house_assistant import deterministic_recommendation, validate_recommendation
from services.horary.models import ChartCalculationRequest, SubjectPerspective
from test_horary_api import api


def _apply_payload():
    question = "Коли помре Путін?"
    subject = SubjectPerspective(
        questioner_perspective="CLIENT_IS_QUERENT", querent_role="CLIENT",
        subject_name="Путін", relationship="OTHER", subject_base_house=7,
        base_house_source="EXPLICIT_BASE_HOUSE",
        source="EXPLICIT_ASTROLOGER_SELECTION", explicit=True,
        accepted=True, perspective_resolved=True,
        reason="Оператор підтвердив кверента та H7.",
    )
    recommendation = validate_recommendation(deterministic_recommendation(
        question, None, "CLIENT_IS_QUERENT", subject, "OTHER_PERSON",
    ))
    return {
        "question": question,
        "event": {
            "datetime": "2026-09-22T12:00:00+02:00",
            "timezone": "Europe/Berlin", "latitude": 51.6586,
            "longitude": 6.6178,
        },
        "house": {"mode": "TURNED", "reference_house": 7, "turned_house_number": 8},
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "OTHER_PERSON",
        "subject_perspective": subject.model_dump(mode="json"),
        "question_understood_at": "2026-09-22T12:00:00+02:00",
        "client_name": "C154-F45", "client_city": "Wesel", "client_country": "Germany",
        "question_channel": "OTHER", "chart_time_source": "MANUAL",
        "house_selection_source": "AI_RECOMMENDED_ACCEPTED",
        "house_recommendation_hash": recommendation.recommendation_hash,
        "proposition_type": "EVENT_OCCURRENCE", "timing_requested": True,
        "timing_intent": "WHEN",
        "semantic_metadata": {
            "house_assistant": recommendation.model_dump(mode="json"),
            "semantic_status": "HOUSE_RECOMMENDATION_READY",
        },
    }


def test_apply_reaches_adapter_and_preserves_death_semantics(api):
    response = api[0].post("/api/horary/cases/calculate", json=_apply_payload())
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]["analysis"]

    assert analysis["chart_calculation"] == "SUCCESS"
    assert analysis["doctrine_status"] == "EVALUATED"
    assert analysis["house_resolution"]["reference_house"] == 7
    assert analysis["house_resolution"]["turned_house_number"] == 8
    assert analysis["house_resolution"]["radical_house"] == 2
    assert analysis["semantic_metadata"]["semantic_status"] == "HOUSE_RECOMMENDATION_READY"
    assert analysis["capabilities"]["significators"] is True
    assert analysis["capabilities"]["final_judgment"] is True
    assert analysis["significators"]["quesited_house_resolution"]["radical_house"] == 2
    assert analysis["perfection_summary"]["status"] == "NO_VERIFIED_PERFECTION"
    assert analysis["final_judgment"]["status"] == "INDETERMINATE"
    assert analysis["timing_answer"]["status"] == "TIMING_NOT_ELIGIBLE"
    assert analysis["timing_answer"]["intent"] == "WHEN"
    assert analysis["final_judgment"]["status"] not in {"YES", "NO", "CONDITIONAL"}


def test_calculation_model_preserves_f33_semantic_inputs():
    payload = ChartCalculationRequest.model_validate(_apply_payload())
    assert payload.semantic_metadata["subject_perspective"]["subject_base_house"] == 7
    assert payload.semantic_metadata["subject_perspective"]["base_house_source"] == "EXPLICIT_BASE_HOUSE"
    assert payload.semantic_metadata["house_assistant"]["matter_role"] == "DEATH_MATTER_OF_PERSON"
    assert payload.semantic_metadata["house_assistant"]["base_house"] == 7
