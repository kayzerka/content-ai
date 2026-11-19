"""C42.6A acceptance controls."""
import hashlib
from pathlib import Path
import pytest
from pydantic import ValidationError
from services.horary.models import SubjectPerspective, HoraryAnalysisRequest, HoraryAnalysisPayloadV1
from services.horary.house_assistant import deterministic_recommendation, recommendation_hash, QuestionTargetRecommendation
from services.horary.adapter import analyze
from services.horary.serialization import analysis_sha256, canonical_json
from test_house_assistant import api

QUESTION = "Коли Дарія почне заробляти гроші онлайн?"
def subject(perspective="ASTROLOGER_IS_QUERENT", relationship="SPOUSE", base=None):
    return SubjectPerspective(questioner_perspective=perspective,
        querent_role="CLIENT" if perspective == "CLIENT_IS_QUERENT" else "ASTROLOGER",
        querent_name="Oleksii", subject_name="Daria", relationship=relationship,
        subject_base_house=base, accepted=True, reason="Explicit operator selection")

@pytest.mark.parametrize("perspective", ["CLIENT_IS_QUERENT", "ASTROLOGER_IS_QUERENT"])
def test_first_person_income(perspective):
    assert deterministic_recommendation("Коли я почну заробляти онлайн?", questioner_perspective=perspective).radical_house == 2

@pytest.mark.parametrize("perspective,role,name", [
    ("CLIENT_IS_QUERENT", "CLIENT", "Dasha"),
    ("ASTROLOGER_IS_QUERENT", "ASTROLOGER", "Oleksii"),
])
def test_explicit_self_subject_is_querent_h1(perspective, role, name):
    value = SubjectPerspective(
        questioner_perspective=perspective, querent_role=role, querent_name=name,
        subject_name=name, subject_base_house=1, source="QUESTIONER_PERSPECTIVE",
        accepted=True, reason="The question is explicitly about the querent.",
    )
    rec = deterministic_recommendation("Коли я почну заробляти онлайн?", questioner_perspective=perspective, subject_perspective=value)
    assert rec.radical_house == 2
    assert rec.subject_perspective.subject_base_house == 1

def test_client_querent_spouse_is_relative_to_client_h7():
    value = SubjectPerspective(
        questioner_perspective="CLIENT_IS_QUERENT", querent_role="CLIENT", querent_name="Dasha",
        subject_name="Oleksii", relationship="SPOUSE", accepted=True,
        reason="The client explicitly asks about their spouse.",
    )
    rec = deterministic_recommendation("Коли мій чоловік почне заробляти онлайн?", questioner_perspective="CLIENT_IS_QUERENT", subject_perspective=value)
    assert (rec.base_house, rec.turned_house, rec.resulting_radical_house) == (7, 2, 8)

@pytest.mark.parametrize("invalid_role", ["CLIENT", "ASTROLOGER"])
def test_identity_roles_are_not_relationship_house_mappings(invalid_role):
    data = subject().model_dump()
    data["relationship"] = invalid_role
    with pytest.raises(ValidationError):
        SubjectPerspective.model_validate(data)

def test_accepted_other_subject_requires_identity_name():
    data = subject().model_dump()
    data["subject_name"] = None
    with pytest.raises(ValidationError):
        SubjectPerspective.model_validate(data)

@pytest.mark.parametrize("perspective", ["CLIENT_IS_QUERENT", "ASTROLOGER_IS_QUERENT", "THIRD_PERSON_SUBJECT"])
@pytest.mark.parametrize("relationship,base,house", [("SPOUSE",7,8),("CHILD",5,6),("OTHER",11,12),(None,7,8)])
def test_explicit_subject_matrix(perspective, relationship, base, house):
    rec = deterministic_recommendation(QUESTION, questioner_perspective=perspective, subject_perspective=subject(perspective, relationship, base))
    assert (rec.base_house,rec.turned_house,rec.resulting_radical_house) == (base,2,house)
    assert rec.timing_intent == "WHEN" and "PERSPECTIVE_REQUIRED" not in rec.reason_codes

@pytest.mark.parametrize("question,house", [("Коли моя дружина Дарія почне заробляти онлайн?",8),("Коли мій чоловік почне заробляти онлайн?",8),("Коли моя дитина почне заробляти гроші?",6)])
@pytest.mark.parametrize("perspective", ["CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"])
def test_explicit_relationship_in_question(question, house, perspective):
    rec = deterministic_recommendation(question, questioner_perspective=perspective)
    assert rec.resulting_radical_house == house and rec.subject_perspective.accepted
    assert rec.timing_intent == "WHEN"

@pytest.mark.parametrize("question", [QUESTION,"When will Daria earn money online?"])
def test_name_alone_fails_closed(question):
    rec = deterministic_recommendation(question, questioner_perspective="THIRD_PERSON_SUBJECT")
    assert "PERSPECTIVE_REQUIRED" in rec.reason_codes and rec.resulting_radical_house is None

def test_when_does_not_change_ownership():
    values=[deterministic_recommendation(q, questioner_perspective="ASTROLOGER_IS_QUERENT", subject_perspective=subject()) for q in (QUESTION,QUESTION.replace("Коли","Чи"))]
    assert [r.resulting_radical_house for r in values] == [8,8]
    assert [r.timing_intent for r in values] == ["WHEN","NONE"]

@pytest.mark.parametrize("role", ["PARENT","SIBLING","FRIEND","BUSINESS_PARTNER","EMPLOYEE","EMPLOYER","OTHER"])
def test_uncertified_relationship_needs_explicit_base(role):
    if role == "SIBLING":
        assert subject(relationship=role).subject_base_house == 3
        return
    if role == "FRIEND":
        assert subject(relationship=role).subject_base_house == 11
        return
    with pytest.raises(ValidationError): subject(relationship=role)
    assert subject(relationship=role,base=9).subject_base_house == 9

@pytest.mark.parametrize("base", [True,0,13,"7",5])
def test_invalid_or_conflicting_spouse_base(base):
    with pytest.raises(ValidationError): subject(base=base)

def test_contract_is_immutable_and_rejects_identity_conflict():
    with pytest.raises(ValidationError): subject().subject_base_house = 5
    data=subject().model_dump(); data['querent_role']='CLIENT'
    with pytest.raises(ValidationError): SubjectPerspective.model_validate(data)

def test_api_real_daria_and_ai_cannot_override_missing_perspective(api):
    client,app=api
    class ForbiddenProvider:
        def generate(self, **kwargs): raise AssertionError("Identity must not reach AI")
    app.state.horary_house_assistant_provider=ForbiddenProvider()
    data=dict(question=QUESTION,questioner_perspective="ASTROLOGER_IS_QUERENT",subject_perspective=subject().model_dump(mode="json"))
    response=client.post('/api/horary/house-assistant',json=data)
    assert response.status_code==200,response.text
    rec=response.json()
    assert (rec['base_house'],rec['turned_house'],rec['resulting_radical_house'],rec['timing_intent'])==(7,2,8,'WHEN')
    assert rec['subject_perspective']['querent_base_house']==1
    parsed=QuestionTargetRecommendation.model_validate(rec)
    assert rec['recommendation_hash']==recommendation_hash(parsed.model_copy(update={'recommendation_hash':None}))
    data.pop('subject_perspective')
    response=client.post('/api/horary/house-assistant',json=data)
    assert response.status_code==200
    assert 'PERSPECTIVE_REQUIRED' in response.json()['reason_codes']

def request_data(horary_request, explicit):
    data=horary_request.model_dump(mode='json')
    data.update(question=QUESTION,questioner_perspective=explicit.questioner_perspective,subject_perspective=explicit.model_dump(mode='json'),house=dict(mode='TURNED',reference_house=explicit.subject_base_house,turned_house_number=2))
    return data

def test_snapshot_geometry_hash_legacy(horary_request):
    data=request_data(horary_request,subject())
    first=analyze(HoraryAnalysisRequest.model_validate(data))
    assert first.status=='COMPLETED_ANALYSIS',first
    data['client_city']='Kyiv';data['subject_perspective']['subject_city']='Paris'
    second=analyze(HoraryAnalysisRequest.model_validate(data))
    assert second.analysis.chart==first.analysis.chart and second.analysis.event==first.analysis.event
    child=analyze(HoraryAnalysisRequest.model_validate(request_data(horary_request,subject(relationship='CHILD'))))
    assert child.analysis_sha256!=first.analysis_sha256 and child.analysis.chart==first.analysis.chart
    assert first.analysis.house_resolution['radical_house']==8
    assert first.analysis.subject_perspective.subject_name=='Daria'
    old=first.analysis.model_dump(mode='python');old.pop('subject_perspective')
    old_bytes=canonical_json(old)
    legacy=HoraryAnalysisPayloadV1.model_validate(old)
    assert canonical_json(legacy.model_dump(mode='python'))==old_bytes
    assert analysis_sha256(legacy)==hashlib.sha256(old_bytes.encode()).hexdigest()

def test_unaccepted_and_conflicting_calculation_rejected(api,horary_request):
    client,_=api
    data=request_data(horary_request,subject('THIRD_PERSON_SUBJECT'));data.pop('subject_perspective')
    response=client.post('/api/horary/analyze',json=data)
    assert response.status_code==422 and response.json()['code']=='PERSPECTIVE_REQUIRED'
    data=request_data(horary_request,subject());data['house']=dict(mode='RADICAL',radical_house=2)
    response=client.post('/api/horary/analyze',json=data)
    assert response.status_code==422 and response.json()['code']=='SUBJECT_HOUSE_CONFLICT'

def test_ui_transports_subject_and_canonical_policy(api):
    client,_=api;policy=client.get('/api/horary/subject-relationships').json()
    assert policy['SPOUSE']==7 and policy['CHILD']==5 and policy['OTHER'] is None and policy['PARENT'] is None
    js=(Path(__file__).parents[1]/'static/js/horary.js').read_text()
    assert js.count('subject_perspective: subjectPerspective()')>=2
    assert "rec.house_source === 'DERIVED' ? 'TURNED'" in js
    assert 'invalidateSubjectRecommendation' in js

def test_named_client_needs_identity_not_just_client_dropdown():
    rec=deterministic_recommendation(QUESTION,questioner_perspective='CLIENT_IS_QUERENT')
    assert 'PERSPECTIVE_REQUIRED' in rec.reason_codes
    explicit=subject('CLIENT_IS_QUERENT',None,1)
    rec=deterministic_recommendation(QUESTION,questioner_perspective='CLIENT_IS_QUERENT',subject_perspective=explicit)
    assert rec.radical_house==2

def test_unaccepted_explicit_subject_cannot_fall_back_to_querent():
    data=subject('CLIENT_IS_QUERENT').model_dump();data.update(accepted=False,subject_base_house=None)
    rec=deterministic_recommendation(QUESTION,questioner_perspective='CLIENT_IS_QUERENT',subject_perspective=SubjectPerspective.model_validate(data))
    assert 'PERSPECTIVE_REQUIRED' in rec.reason_codes

def test_subject_policy_provenance_round_trip():
    value=subject()
    assert value.base_house_source=='RELATIONSHIP_POLICY'
    assert SubjectPerspective.model_validate_json(value.model_dump_json())==value


def test_provider_cannot_supply_accepted_identity():
    from services.horary.house_assistant import validate_provider_recommendation, HouseAssistantError
    rec=deterministic_recommendation(QUESTION,questioner_perspective='ASTROLOGER_IS_QUERENT',subject_perspective=subject())
    with pytest.raises(HouseAssistantError,match="AI cannot create"):
        validate_provider_recommendation(rec.model_dump())
