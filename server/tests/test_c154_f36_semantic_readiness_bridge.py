from services.horary.house_assistant import deterministic_recommendation, validate_recommendation
from services.horary.models import HoraryAnalysisRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from test_horary_api import api


QUESTION = "Коли помре Путін?"


def _payload(*, accepted=True, hash_override=None):
    perspective = {
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "querent_role": "CLIENT",
        "subject_name": "Путін",
        "subject_base_house": 1,
        "base_house_source": "EXPLICIT_BASE_HOUSE",
        "accepted": accepted,
        "perspective_resolved": accepted,
        "source": "QUESTIONER_PERSPECTIVE",
        "reason": "confirmed",
    }
    request = HoraryAnalysisRequest.model_validate({
        "question": QUESTION,
        "event": {
            "datetime": "2026-09-22T12:00:00+02:00",
            "timezone": "Europe/Berlin",
            "latitude": 51.6586,
            "longitude": 6.6178,
        },
        "house": {"mode": "TURNED", "reference_house": 1, "turned_house_number": 8},
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "subject_mode": "SELF",
        "subject_perspective": perspective,
    })
    recommendation = validate_recommendation(deterministic_recommendation(
        QUESTION, "EVENT_OCCURRENCE", "CLIENT_IS_QUERENT", request.subject_perspective, "SELF",
    ))
    unresolved_v21 = classify_subject_entity_v21(QUESTION, questioner_role="QUESTIONER")
    payload = request.model_dump(mode="json")
    payload.update({
        "question_understood_at": payload["event"]["datetime"],
        "client_name": "C154-F36",
        "client_city": "Wesel",
        "client_country": "Germany",
        "question_channel": "OTHER",
        "chart_time_source": "MANUAL",
        "house_selection_source": "AI_RECOMMENDED_ACCEPTED",
        "house_assistant_version": "HORARY_HOUSE_ASSISTANT_PROMPT_V1",
        "house_recommendation_hash": hash_override or recommendation.recommendation_hash,
        "proposition_type": "EVENT_OCCURRENCE",
        "timing_requested": True,
        "timing_intent": "WHEN",
        "semantic_metadata": {
            "house_assistant": recommendation.model_dump(mode="json"),
            "subject_entity_v2_1": unresolved_v21.model_dump(mode="json"),
            "semantic_status": "HOUSE_RECOMMENDATION_READY",
        },
        "subject_entity_v2_1": unresolved_v21.model_dump(mode="json"),
    })
    return payload


def test_f36_real_apply_bridge_reaches_engine_with_f33_metadata(api):
    response = api[0].post("/api/horary/cases/calculate", json=_payload())
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]["analysis"]
    assert analysis["doctrine_status"] == "EVALUATED"
    assert analysis["house_resolution"]["turned_house_number"] == 8
    assert analysis["perfection_summary"]["status"] == "NO_VERIFIED_PERFECTION"
    assert analysis["capabilities"]["significators"] is True
    assert analysis["capabilities"]["final_judgment"] is True
    assert analysis["semantic_metadata"].get("subject_entity_v2_1") is None


def test_f36_mismatched_f33_provenance_remains_unresolved(api):
    response = api[0].post("/api/horary/cases/calculate", json=_payload(hash_override="0" * 64))
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]["analysis"]
    assert analysis["doctrine_status"] == "UNRESOLVED"
    assert analysis["perfection_summary"]["reason"] == "SEMANTIC_READINESS_UNRESOLVED"
    assert analysis["capabilities"]["significators"] is False


def test_f36_browser_stale_perspective_is_reconciled_from_certified_recommendation(api):
    """A post-clarification browser form may still contain its old identity snapshot.

    The accepted, hash-validated F33 recommendation remains the only authority
    for the resolved ownership and subject; the stale form must not downgrade
    readiness.
    """
    payload = _payload()
    payload["questioner_perspective"] = "UNRESOLVED"
    payload["subject_perspective"] = {
        "questioner_perspective": "UNRESOLVED",
        "querent_role": "UNRESOLVED",
        "subject_name": None,
        "accepted": False,
        "perspective_resolved": False,
        "source": "QUESTIONER_PERSPECTIVE",
        "explicit": True,
        "reason": "stale pre-clarification browser state",
    }
    response = api[0].post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]["analysis"]
    assert analysis["doctrine_status"] == "EVALUATED"
    assert analysis["house_resolution"]["turned_house_number"] == 8
    assert analysis["perfection_summary"]["status"] == "NO_VERIFIED_PERFECTION"
