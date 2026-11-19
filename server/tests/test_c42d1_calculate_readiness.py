from test_horary_api import api
from pydantic import ValidationError
from services.horary.models import HoraryAnalysisRequest

def _payload(request, question, house):
    payload = request.model_dump(mode='json')
    payload.update({'question': question, 'questioner_perspective':'CLIENT_IS_QUERENT', 'subject_mode':'OTHER', 'subject_perspective':None, 'client_name':'Dasha', 'client_city':'Не вказано', 'client_country':'Не вказано', 'question_channel':'OTHER', 'chart_time_source':'SERVER_NOW', 'chart_input_country':'Німеччина', 'chart_input_place':'Wesel', 'horizon_mode':'DEADLINE', 'horizon_amount':None, 'horizon_unit':None, 'horizon_deadline':'2027-12-31T22:59:59+00:00', 'lilly_timing_inputs':[], 'frawley_timing_inputs':[], 'is_first_asking_this_question':'UNKNOWN', 'question_understood_at':payload['event']['datetime'], 'event':{**payload['event'],'location_name':'Wesel, Deutschland'}, 'house':house})
    return payload

def test_unresolved_matter_with_missing_house_returns_precise_validation(api, horary_request):
    payload = _payload(horary_request, "Чи почнеться війна у Німеччині у 2027 році?", {"mode": "RADICAL", "radical_house": 0})
    response = api[0].post("/api/horary/cases/calculate", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "REQUEST_VALIDATION_ERROR"
    try:
        HoraryAnalysisRequest.model_validate(payload)
    except ValidationError as exc:
        detail = exc.errors()[0]
        assert detail["loc"][-1] == "radical_house"
        assert detail["type"] == "greater_than_equal"
    else:
        raise AssertionError("invalid radical house unexpectedly validated")

def test_unresolved_matter_can_continue_after_explicit_manual_radical_house(api, horary_request):
    response=api[0].post('/api/horary/cases/calculate',json=_payload(horary_request,'Чи почнеться війна у Німеччині у 2027 році?',{'mode':'RADICAL','radical_house':8}))
    assert response.status_code==200,response.text; assert response.json()['status']=='SAVED_CALCULATION'

def test_deadline_does_not_block_manual_calculation(api, horary_request):
    response=api[0].post('/api/horary/cases/calculate',json=_payload(horary_request,'Чи отримаю я гроші у 2027 році?',{'mode':'RADICAL','radical_house':2}))
    assert response.status_code==200,response.text

def test_unresolved_matter_can_continue_after_manual_derived_structure(api, horary_request):
    response = api[0].post('/api/horary/cases/calculate', json=_payload(
        horary_request, 'Чи почнеться війна у Німеччині у 2027 році?',
        {'mode': 'TURNED', 'reference_house': 7, 'turned_house_number': 2},
    ))
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'SAVED_CALCULATION'
