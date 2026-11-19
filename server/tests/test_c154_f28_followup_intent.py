"""C154-F28 provider follow-up intent validation regressions."""
from test_house_clarification import api, start, answer, SemanticProvider


def _assert_no_house(result, *, death=False):
    # F33 now certifies SELF death as H1 -> H8.  This helper retains the
    # original F28 safety assertion while accepting that approved result.
    if death:
        assert result['house_source'] == 'DERIVED'
        assert (result['base_house'], result['turned_house'], result['resulting_radical_house']) == (1, 8, 8)
    else:
        assert all(result[key] is None for key in ('radical_house', 'base_house', 'turned_house', 'resulting_radical_house'))
    assert result['role_bindings'] == []


def test_death_question_rejects_unrelated_war_followup(api):
    client, app = api
    context, recommendation = start(client, 'Коли помре Путін?')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': 'Коли помре кверент, який є Путіним?',
        'clarification_question': 'Між якими сторонами або державами ви питаєте про можливий початок війни?',
    })
    result = answer(client, context, recommendation, 'кверент')
    assert result['timing_intent'] == 'WHEN'
    assert result['clarification']['clarified_question'] == 'Коли помре Путін?'
    assert 'війни' not in result['clarification']['messages'][-1]['text']
    assert 'WAR_START' not in str(result)
    _assert_no_house(result, death=True)


def test_genuine_war_question_keeps_war_party_followup(api):
    client, app = api
    context, recommendation = start(client, 'Чи буде війна в Польщі?')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': None,
        'clarification_question': 'Між якими сторонами або державами ви питаєте про можливий початок війни?',
    })
    result = answer(client, context, recommendation, 'Україна та Росія')
    assert result['clarification']['messages'][-1]['text'].startswith('Між якими сторонами')
    assert result['clarification']['status'] == 'REQUIRED'
    _assert_no_house(result)


def test_unrelated_provider_followup_does_not_reenter_rewrite_branch(api):
    client, app = api
    context, recommendation = start(client, 'Коли помре Путін?')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': 'Коли помре кверент, який є Путіним?',
        'clarification_question': 'Який ваш улюблений колір?',
    })
    result = answer(client, context, recommendation, 'кверент')
    assert result['timing_intent'] == 'WHEN'
    assert 'Який ваш улюблений колір?' not in str(result)
    assert 'WAR_START' not in str(result)
    _assert_no_house(result, death=True)
