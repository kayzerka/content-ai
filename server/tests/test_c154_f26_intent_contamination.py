"""The original event must survive an unrelated provider rewrite."""
from test_house_clarification import api, start, answer, SemanticProvider


def test_death_timing_cannot_become_war_start(api):
    client, app = api
    context, recommendation = start(client, 'Коли помре Путін?')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': 'Коли почнеться війна між Україною та Росією?',
        'clarification_question': None,
    })
    result = answer(client, context, recommendation, 'Кверент')
    assert result['timing_intent'] == 'WHEN'
    assert result['clarification']['clarified_question'] == 'Коли помре Путін?'
    assert result['semantic_status'] == 'HOUSE_RECOMMENDATION_READY'
    assert result['house_source'] == 'DERIVED'
    assert (result['base_house'], result['turned_house'], result['resulting_radical_house']) == (1, 8, 8)
    assert 'WAR_START' not in str(result)
    assert 'початок війни' not in result['clarification']['messages'][-1]['text']
    assert result['radical_house'] is None
