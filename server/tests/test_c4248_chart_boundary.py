"""Real route + subprocess + temporary persistence regression for chart isolation."""
import pytest
from test_horary_api import api, _configured_operator_access
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from horary_engine.houses import resolve_turned_house


def calculation_payload(request):
    payload = request.model_dump(mode="json")
    payload.update(client_name="C42.48 test", client_city="Berlin", client_country="Germany",
                   question_understood_at=payload["event"]["datetime"], armed_contact_home_side=None)
    return payload


@pytest.mark.parametrize("house", [
    {"mode": "RADICAL", "radical_house": 7},
    {"mode": "TURNED", "reference_house": 7, "turned_house_number": 2},
])
@pytest.mark.parametrize("status", ["SEMANTICALLY_UNCLEAR", "HOUSE_DOCTRINE_UNRESOLVED",
    "PROPOSITION_CLARIFICATION_REQUIRED", "PERSPECTIVE_REQUIRED", "HOUSE_BINDING_PARTIAL"])
def test_unresolved_chart_saved_and_reloadable(api, horary_request, house, status):
    client, app = api
    payload = calculation_payload(horary_request)
    payload.update(house=house, proposition_type="FUTURE_PROPOSITION", semantic_status=status)
    response = client.post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()["analysis"]
    a = result["analysis"]
    assert a["chart_calculation"] == "SUCCESS"
    assert a["doctrine_status"] == "UNRESOLVED"
    assert len(a["chart"]["cusps"]) == 12
    assert len(a["chart"]["planets"]) == 7
    expected = 7 if house["mode"] == "RADICAL" else resolve_turned_house(7, 2).radical_house
    assert a["house_resolution"]["radical_house"] == expected
    assert a["final_judgment"] is None
    assert a["capabilities"]["outcome_timing"] is False
    assert a["semantic_metadata"]["proposition_type"] == "FUTURE_PROPOSITION"
    stored = app.state.horary_repository.get(result["analysis_sha256"])
    stored_json = stored.model_dump(mode="json")
    retrieved_json = client.get('/api/horary/analyses/' + result['analysis_sha256']).json()

    # Persistence preserves the immutable analysis/hash while changing only
    # envelope authority from current calculation to saved snapshot.
    assert stored_json["analysis"] == result["analysis"]
    assert stored_json["analysis_sha256"] == result["analysis_sha256"]
    assert stored_json["analysis_authority"]["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert stored_json["analysis_authority"]["analysis_sha256"] == result["analysis_sha256"]
    assert stored_json["analysis_authority"]["engine"] == result["analysis"]["engine"]

    assert retrieved_json == stored_json


def test_certified_roles_transport(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)
    entity = classify_subject_entity_v21("Чи буде війна між Німеччиною та Росією?", armed_contact_home_side="Germany")
    payload.update(proposition_type="ARMED_CONTACT_BETWEEN_SIDES", subject_entity_v2_1=entity.model_dump(mode="json"))
    response = client.post('/api/horary/cases/calculate', json=payload)
    assert response.status_code == 200, response.text
    a = response.json()['analysis']['analysis']
    assert a['chart_calculation'] == 'SUCCESS'
    assert a['doctrine_status'] == 'EVALUATED'
    assert a['semantic_metadata']['subject_entity_v2_1'] == entity.model_dump(mode='json')


@pytest.mark.parametrize('field,value', [('latitude', 91), ('longitude', 181), ('timezone', 'Invalid/Zone'), ('datetime', 'bad')])
def test_bad_astronomy_still_422(api, horary_request, field, value):
    client, _ = api
    payload = calculation_payload(horary_request)
    payload['event'][field] = value
    assert client.post('/api/horary/cases/calculate', json=payload).status_code == 422


def test_bad_house_and_unknown_core_field_rejected(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)
    payload['house']['radical_house'] = 13
    assert client.post('/api/horary/cases/calculate', json=payload).status_code == 422
    payload['house']['radical_house'] = 7
    payload['invented_core_option'] = True
    assert client.post('/api/horary/cases/calculate', json=payload).status_code == 422


def test_future_semantics_not_trusted_by_analysis(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)
    payload['proposition_type'] = 'UNRECOGNIZED_FUTURE'
    response = client.post('/api/horary/cases/calculate', json=payload)
    assert response.status_code == 200, response.text
    assert response.json()['analysis']['analysis']['doctrine_status'] == 'UNRESOLVED'
    strict = horary_request.model_dump(mode='json')
    strict['proposition_type'] = 'UNRECOGNIZED_FUTURE'
    assert client.post('/api/horary/analyze', json=strict).status_code == 422


def test_invalid_semantic_shape_is_quarantined(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)
    payload['subject_entity_v2'] = {'future_version': 99}
    response = client.post('/api/horary/cases/calculate', json=payload)
    assert response.status_code == 200, response.text
    assert response.json()['analysis']['analysis']['doctrine_status'] == 'UNRESOLVED'


def test_unsupported_assistant_is_advisory(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)
    payload.update(semantic_status='HOUSE_DOCTRINE_UNRESOLVED',
                   semantic_metadata={'house_assistant': {'house_source': 'UNSUPPORTED'}},
                   questioner_perspective='THIRD_PERSON_SUBJECT', subject_perspective=None)
    response = client.post('/api/horary/cases/calculate', json=payload)
    assert response.status_code == 200, response.text
    a = response.json()['analysis']['analysis']
    assert a['house_resolution']['radical_house'] == 7
    assert a['chart_calculation'] == 'SUCCESS'
    assert a['semantic_metadata']['house_assistant']['house_source'] == 'UNSUPPORTED'


def test_manual_house_wins_execution_despite_subject_conflict(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)
    payload.update(questioner_perspective='CLIENT_IS_QUERENT',
        subject_perspective={'questioner_perspective':'CLIENT_IS_QUERENT',
            'querent_role':'CLIENT','subject_name':'Spouse','relationship':'SPOUSE',
            'subject_base_house':7,'accepted':True,'reason':'Explicit spouse'},
        house={'mode':'TURNED','reference_house':5,'turned_house_number':2})
    response = client.post('/api/horary/cases/calculate', json=payload)
    assert response.status_code == 200, response.text
    a = response.json()['analysis']['analysis']
    assert a['house_resolution']['radical_house'] == resolve_turned_house(5, 2).radical_house
    assert a['doctrine_status'] == 'UNRESOLVED'

def test_armed_contact_specialized_proposition_survives_calculation_boundary(api, horary_request):
    client, _ = api
    payload = calculation_payload(horary_request)

    entity = classify_subject_entity_v21(
        "Чи буде війна між Німеччиною та Росією?",
        armed_contact_home_side="Germany",
    )

    payload.update(
        proposition_type="ARMED_CONTACT_BETWEEN_SIDES",
        subject_entity_v2_1=entity.model_dump(mode="json"),
    )

    response = client.post(
        "/api/horary/cases/calculate",
        json=payload,
    )

    assert response.status_code == 200, response.text

    analysis = response.json()["analysis"]["analysis"]

    assert analysis["chart_calculation"] == "SUCCESS"
    assert analysis["doctrine_status"] == "EVALUATED"

    proposition = analysis["proposition"]

    assert proposition is not None
    assert proposition["proposition_family"] == "ARMED_CONTACT"
    assert proposition["proposition_type"] == "ARMED_CONTACT_BETWEEN_SIDES"
    assert proposition["armed_contact"] is not None
    assert proposition["judgment_status"] == "NOT_EVALUABLE"

    # The specialized evaluator ran successfully.  The result adapter now
    # exposes a canonical, event-bound CANNOT_DETERMINE judgment so the
    # client can distinguish missing doctrine from a missing proposition.
    assert analysis["final_judgment"]["status"] == "CANNOT_DETERMINE"
    assert analysis["final_judgment"]["event_id"] == analysis["event_contract"]["event_id"]
