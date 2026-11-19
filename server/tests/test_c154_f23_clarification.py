"""F22 counterexamples and pending-slot guards through the HTTP boundary."""
import pytest

from test_house_clarification import api, start, answer, SemanticProvider
from services.horary import clarification
from services.horary.house_assistant import QuestionTargetRecommendation


def assert_other_without_house(result):
    subject = result['subject_perspective']
    assert subject['subject_name'] == 'Путін'
    assert subject['relationship'] == 'OTHER'
    assert subject['subject_base_house'] is None
    assert subject['accepted'] is False
    assert all(result[key] is None for key in (
        'radical_house', 'base_house', 'turned_house', 'resulting_radical_house'))
    assert result['role_bindings'] == []


@pytest.mark.parametrize('perspective', ['CLIENT_IS_QUERENT', 'UNRESOLVED'])
def test_identity_paraphrase_does_not_reask_answered_subject(api, perspective):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective=perspective)
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': None, 'clarification_question': 'Ви питаєте про себе чи про Путіна?',
    })
    result = answer(client, context, rec, 'стороння людина')
    assert_other_without_house(result)
    assert 'Ви питаєте про себе чи про Путіна?' != result['clarification']['messages'][-1]['text']
    if perspective == 'UNRESOLVED':
        assert result['missing_fields'] == ['questioner_perspective']
        assert result['questioner_perspective'] == 'UNRESOLVED'
    else:
        assert result['clarification']['status'] == 'DOCTRINE_UNRESOLVED'


def test_combined_answer_preserves_independent_querent_and_subject(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?',
    })
    result = answer(client, context, rec, 'Я кверент, а він стороння людина')
    assert_other_without_house(result)
    assert result['questioner_perspective'] == 'CLIENT_IS_QUERENT'
    assert result['clarification']['status'] == 'DOCTRINE_UNRESOLVED'


def test_client_choice_uses_pending_question_not_word_occurrence(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider(*[{
        'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?',
    } for _ in range(2)])
    first = answer(client, context, rec, 'стороння людина')
    assert 'Хто є кверентом' in first['clarification']['messages'][-1]['text']
    result = answer(client, context, first, 'клієнт')
    assert_other_without_house(result)
    assert result['questioner_perspective'] == 'CLIENT_IS_QUERENT'
    assert result['clarification']['status'] == 'DOCTRINE_UNRESOLVED'
    assert [m['text'] for m in result['clarification']['messages'] if m['role'] == 'user'] == ['стороння людина', 'клієнт']


@pytest.mark.parametrize('text', ['клієнт', 'Він клієнт', 'Не я кверент, він стороння людина'])
def test_client_or_negated_querent_is_not_unconditional_ownership(api, text):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?',
    })
    result = answer(client, context, rec, text)
    assert result['questioner_perspective'] == 'UNRESOLVED'
    assert result['resulting_radical_house'] is None


def test_short_client_requires_actual_pending_ownership_question(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?',
    })
    first = answer(client, context, rec, 'стороння людина')
    previous = QuestionTargetRecommendation.model_validate(first)
    subject = clarification._resolved_perspective_from_answer(
        previous, 'клієнт', 'UNRESOLVED', pending_question='Яку саме подію ви перевіряєте?')
    assert subject.questioner_perspective == 'UNRESOLVED'
    assert subject.relationship == 'OTHER'
