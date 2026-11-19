import json

from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from test_horary_api import api


QUESTION = "Чи почнетьься війна Германії з Росією у 2028 році?"
CHART_MOMENT = "2026-10-05T02:03:40.518002-04:00"


def _browser_payload():
    entity = classify_subject_entity_v21(QUESTION)
    recommendation = recommendation_from_subject_entity_v21(entity)
    return {
        "calculation_contract": "CHART_CALCULATION_V1",
        "question": QUESTION,
        "event": {
            "datetime": CHART_MOMENT,
            "timezone": "America/Detroit",
            "latitude": 42.3315509,
            "longitude": -83.0466403,
        },
        # Multi-role state bindings are carried by the semantic entity.  The
        # chart envelope remains a neutral radical request; H10/H7 must not be
        # serialized as a TURNED reference/relative pair.
        "house": {"mode": "RADICAL", "radical_house": 1},
        "questioner_perspective": "CLIENT_IS_QUERENT",
        "question_understood_at": CHART_MOMENT,
        "client_name": "C89 browser contract",
        "client_city": "Detroit",
        "client_country": "United States",
        "semantic_metadata": {
            "house_assistant": recommendation.model_dump(mode="json"),
            "subject_entity_v2_1": entity.model_dump(mode="json"),
            "proposition_type": "WAR_START",
            "semantic_status": "HOUSE_BINDING_READY",
        },
        "subject_entity_v2_1": entity.model_dump(mode="json"),
        "proposition_type": "WAR_START",
        "house_selection_source": "AI_RECOMMENDED_ACCEPTED",
        "horizon_mode": "DEADLINE",
        "horizon_deadline": "2028-12-31T23:59:59.000Z",
    }


def test_real_browser_contract_keeps_war_start_and_applies_event_roles(api):
    client, _ = api
    response = client.post("/api/horary/cases/calculate", json=_browser_payload())
    assert response.status_code == 200, response.text
    body = response.json()
    analysis = body["analysis"]["analysis"]
    assert analysis["proposition_type"] == "WAR_START"
    assert analysis["event_contract"]["intent"] == "WAR_START"
    assert analysis["event_contract"]["proposition_family"] == "WAR_START"
    assert analysis["capabilities"]["significators"] is True
    assert analysis["capabilities"]["perfection_analysis"] is True
    assert analysis["capabilities"]["final_judgment"] is True
    assert analysis["final_judgment"]["proposition_type"] == "WAR_START"
    assert analysis["final_judgment"]["status"] == "PREVENTED"
    assert analysis["perfection"]["direct"]["status"] == "PROHIBITION_VERIFIED"
    assert [(item["entity"], item["radical_house"]) for item in analysis["event_contract"]["roles"][:2]] == [
        ("Germany", 10), ("Russia", 7)
    ]
    case = client.get(f"/api/horary/cases/{body['case_id']}")
    assert case.status_code == 200
    snapshot = json.loads(case.json()["predictions"][0]["snapshot_json"])
    assert snapshot["analysis"]["proposition_type"] == "WAR_START"
