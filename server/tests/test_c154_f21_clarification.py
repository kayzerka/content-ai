"""Named-person clarification through the real HTTP continuation boundary."""
import pytest

from test_house_clarification import api, start, answer, SemanticProvider
from services.horary import clarification
from services.horary.house_assistant import HouseAssistantError, validate_subject_house
from services.horary.models import SubjectPerspective
from types import SimpleNamespace


@pytest.mark.parametrize('perspective', ['CLIENT_IS_QUERENT', 'UNRESOLVED'])
@pytest.mark.parametrize('provider_followup', [None, 'Ким ця особа є для кверента?'])
def test_third_person_http_answer_survives_provider_repetition(api, perspective, provider_followup):
    client, app = api
    context, initial = start(
        client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON',
        questioner_perspective=perspective,
    )
    assert initial['semantic_status'] == 'PERSPECTIVE_REQUIRED'
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': None if provider_followup else context['question'],
        'clarification_question': provider_followup,
    })
    result = answer(client, context, initial, 'стороння людина')
    subject = result.get('subject_perspective')
    assert subject is not None, 'Explicit third-person identity was lost'
    assert subject['subject_name'] == 'Путін'
    assert subject['relationship'] == 'OTHER'
    assert subject['questioner_perspective'] == perspective
    assert subject['querent_role'] == ('CLIENT' if perspective == 'CLIENT_IS_QUERENT' else 'UNRESOLVED')
    assert subject['querent_name'] is None
    assert subject['accepted'] is False
    assert subject['subject_base_house'] is None
    assert all(result[field] is None for field in ('radical_house', 'base_house', 'turned_house', 'resulting_radical_house'))
    assert result['role_bindings'] == []
    chat = result['clarification']
    assert [m['text'] for m in chat['messages'] if m['role'] == 'user'] == ['стороння людина']
    assert chat['messages'][-1]['text'] != chat['messages'][0]['text']
    assert 'Ким ця особа є для кверента?' not in chat['messages'][-1]['text']
    if perspective == 'CLIENT_IS_QUERENT':
        assert result['semantic_status'] == 'HOUSE_DOCTRINE_UNRESOLVED'
        assert subject['perspective_resolved'] is True
        assert result['clarification_required'] is False
        assert chat['status'] == 'DOCTRINE_UNRESOLVED'
        assert chat['continuation_token'] is None
    else:
        assert subject['perspective_resolved'] is False
        assert result['missing_fields'] == ['questioner_perspective']
        assert chat['status'] == 'REQUIRED'
        assert 'Хто є кверентом' in chat['messages'][-1]['text']


@pytest.mark.parametrize('text', ['стороння людина', 'чужа людина', 'третя особа', 'інша особа', 'не я', 'не кверент'])
@pytest.mark.parametrize('perspective,role', [('CLIENT_IS_QUERENT', 'CLIENT'), ('ASTROLOGER_IS_QUERENT', 'ASTROLOGER'), ('UNRESOLVED', 'UNRESOLVED')])
def test_third_person_phrasings_do_not_invent_questioner_or_house(api, text, perspective, role):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective=perspective)
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': 'Чи повернусь я?', 'clarification_question': None,
    })
    result = answer(client, context, rec, text)
    subject = result['subject_perspective']
    assert subject['relationship'] == 'OTHER'
    assert subject['subject_name'] == 'Путін'
    assert subject['querent_role'] == role
    assert subject['questioner_perspective'] == perspective
    assert subject['subject_base_house'] is None
    assert subject['accepted'] is False
    assert result['resulting_radical_house'] is None
    assert result['clarification']['clarified_question'] == context['question']
    # Provider receives established facts, never a house or an invented querent.
    facts = app.state.horary_house_assistant_provider.calls[0]['previous_semantic_result']['subject_perspective']
    assert facts['subject_name'] == 'Путін' and facts['relationship'] == 'OTHER'
    assert 'subject_base_house' not in facts


@pytest.mark.parametrize('ownership,perspective,role', [('Я кверент', 'CLIENT_IS_QUERENT', 'CLIENT'), ('Я астролог', 'ASTROLOGER_IS_QUERENT', 'ASTROLOGER')])
def test_questioner_answer_preserves_prior_third_person_across_signed_turns(api, ownership, perspective, role):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    provider = SemanticProvider(*[{'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?'} for _ in range(2)])
    app.state.horary_house_assistant_provider = provider
    first = answer(client, context, rec, 'стороння людина')
    state = clarification._decode(first['clarification']['continuation_token'])
    assert state.recommendation['subject_perspective']['relationship'] == 'OTHER'
    result = answer(client, context, first, ownership)
    assert result['subject_perspective']['subject_name'] == 'Путін'
    assert result['subject_perspective']['relationship'] == 'OTHER'
    assert result['subject_perspective']['querent_role'] == role
    assert result['questioner_perspective'] == perspective
    assert result['subject_perspective']['subject_base_house'] is None
    assert result['clarification']['status'] == 'DOCTRINE_UNRESOLVED'
    assert result['clarification']['turn_count'] == 2
    assert [m['text'] for m in result['clarification']['messages'] if m['role'] == 'user'] == ['стороння людина', ownership]
    assert provider.calls[-1]['original_question'] == context['question']


def test_partial_identity_survives_max_turns_without_reasking_subject(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider(*[{
        'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?',
    } for _ in range(4)])
    for text in ['не кверент', 'Ще не знаю', 'Не визначився', 'Не знаю']:
        rec = answer(client, context, rec, text)
        assert rec['subject_perspective']['relationship'] == 'OTHER'
        assert rec['questioner_perspective'] == 'UNRESOLVED'
        assert rec['resulting_radical_house'] is None
        assert 'Ким ця особа' not in rec['clarification']['messages'][-1]['text']
    assert rec['clarification']['status'] == 'EXHAUSTED'
    assert rec['clarification']['turn_count'] == 4
    assert rec['clarification']['continuation_token'] is None
    assert len(rec['clarification']['messages']) == 9


def test_remaining_event_slot_does_not_erase_established_identity(api):
    client, app = api
    context, rec = start(client, 'Путін?', subject_mode='OTHER_PERSON', questioner_perspective='CLIENT_IS_QUERENT')
    provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Яку саме подію щодо цієї особи ви перевіряєте?'},
        {'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?'},
        {'clarified_question': 'Чи повернеться Путін?', 'clarification_question': None},
    )
    app.state.horary_house_assistant_provider = provider
    first = answer(client, context, rec, 'стороння людина')
    assert first['missing_fields'] == ['event']
    assert first['clarification']['status'] == 'REQUIRED'
    second = answer(client, context, first, 'Ще уточнюю подію')
    assert second['subject_perspective'] == first['subject_perspective']
    assert second['missing_fields'] == ['event']
    assert 'Яку саме подію' in second['clarification']['messages'][-1]['text']
    final = answer(client, context, second, 'Чи повернеться він?')
    assert final['subject_perspective']['subject_name'] == 'Путін'
    assert final['subject_perspective']['relationship'] == 'OTHER'
    assert final['clarification']['status'] == 'DOCTRINE_UNRESOLVED'
    assert final['resulting_radical_house'] is None


def test_existing_partial_subject_contract_round_trips_but_cannot_authorize_house():
    subject = SubjectPerspective(
        subject_name='Путін', relationship='OTHER', questioner_perspective='UNRESOLVED',
        querent_role='UNRESOLVED', source='EXPLICIT_QUESTION_RELATIONSHIP',
        accepted=False, perspective_resolved=False,
    )
    assert SubjectPerspective.model_validate_json(subject.model_dump_json()) == subject
    with pytest.raises(HouseAssistantError):
        validate_subject_house(SimpleNamespace(subject_perspective=subject, questioner_perspective='UNRESOLVED'))


@pytest.mark.parametrize('question', [
    'Яку суму він має повернути кверенту?',
    'Яку подію ви перевіряєте щодо сторонньої людини?',
])
def test_distinct_event_followup_is_not_an_identity_repeat(question):
    assert not clarification._repeats_subject_identity(question)


def test_named_spouse_retains_existing_relationship_resolution(api):
    client, app = api
    context, initial = start(client, 'Чи повернеться Олексій?', subject_mode='OTHER_PERSON', questioner_perspective='CLIENT_IS_QUERENT')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': 'Чи повернеться мій чоловік?', 'clarification_question': None,
    })
    result = answer(client, context, initial, 'Це мій чоловік')
    assert result['subject_perspective']['relationship'] == 'SPOUSE'
    assert result['subject_perspective']['subject_name'] == 'Олексій'
    assert result['clarification']['clarified_question'] == 'Чи повернеться мій чоловік?'
