"""C154-F25 semantic-slot and clarification-state regressions."""
from test_house_clarification import api, start, answer, SemanticProvider


def _assert_no_house(result):
    subject = result['subject_perspective']
    assert subject['subject_base_house'] is None
    assert all(result[key] is None for key in ('radical_house', 'base_house', 'turned_house', 'resulting_radical_house'))
    assert result['role_bindings'] == []


def test_pending_astrologer_choice_resolves_only_in_context(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?'},
        {'clarified_question': None, 'clarification_question': None},
    )
    first = answer(client, context, rec, 'стороння людина')
    result = answer(client, context, first, 'астролог')
    assert result['questioner_perspective'] == 'ASTROLOGER_IS_QUERENT'
    assert result['subject_perspective']['relationship'] == 'OTHER'
    _assert_no_house(result)


def test_explicit_subject_correction_replaces_stale_other(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?'},
        {'clarified_question': None, 'clarification_question': None},
    )
    first = answer(client, context, rec, 'стороння людина')
    result = answer(client, context, first, 'Я помилився: названа особа — це я, я кверент.')
    assert not (result['subject_perspective']['relationship'] == 'OTHER'
                and result['clarification']['status'] == 'DOCTRINE_UNRESOLVED')
    _assert_no_house(result)


def test_contradictory_ownership_stays_unresolved(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='UNRESOLVED')
    app.state.horary_house_assistant_provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Ким ця особа є для кверента?'},
    )
    result = answer(client, context, rec, 'Я кверент і я не кверент, він стороння людина')
    assert result['questioner_perspective'] == 'UNRESOLVED'
    assert result['subject_perspective']['perspective_resolved'] is False
    _assert_no_house(result)


def test_later_astrologer_correction_is_not_ignored(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='CLIENT_IS_QUERENT')
    app.state.horary_house_assistant_provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Яку саме подію щодо цієї особи ви перевіряєте?'},
        {'clarified_question': None, 'clarification_question': None},
    )
    first = answer(client, context, rec, 'стороння людина')
    result = answer(client, context, first, 'Я не кверент, я астролог, питання ставлю від себе.')
    assert result['questioner_perspective'] == 'ASTROLOGER_IS_QUERENT'
    _assert_no_house(result)


def test_unrelated_provider_question_is_not_exposed(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='CLIENT_IS_QUERENT')
    app.state.horary_house_assistant_provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Який ваш улюблений колір?'},
    )
    result = answer(client, context, rec, 'стороння людина')
    assert result['clarification']['status'] == 'DOCTRINE_UNRESOLVED'
    assert result['clarification']['messages'][-1]['text'] != 'Який ваш улюблений колір?'
    _assert_no_house(result)


def test_identity_paraphrase_is_not_repeated(api):
    client, app = api
    context, rec = start(client, 'Чи повернеться Путін?', subject_mode='OTHER_PERSON', questioner_perspective='CLIENT_IS_QUERENT')
    app.state.horary_house_assistant_provider = SemanticProvider(
        {'clarified_question': None, 'clarification_question': 'Путін — це ви?'},
    )
    result = answer(client, context, rec, 'стороння людина')
    assert result['clarification']['status'] == 'DOCTRINE_UNRESOLVED'
    assert result['clarification']['messages'][-1]['text'] != 'Путін — це ви?'
    _assert_no_house(result)
