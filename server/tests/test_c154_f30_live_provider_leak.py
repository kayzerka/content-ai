"""C154-F30 live-provider field-shape regression."""
from test_house_clarification import api, start, answer, SemanticProvider


def test_candidate_only_provider_rewrite_cannot_emit_war_prompt(api):
    client, app = api
    context, recommendation = start(client, 'Коли помре Путін?')
    app.state.horary_house_assistant_provider = SemanticProvider({
        'clarified_question': 'Коли помре кверент, який є Путіним?',
        'clarification_question': None,
    })
    result = answer(client, context, recommendation, 'кверент')
    assert result['timing_intent'] == 'WHEN'
    assert result['clarification']['clarified_question'] == 'Коли помре Путін?'
    assert 'Між якими сторонами' not in result['clarification']['messages'][-1]['text']
    assert 'WAR_START' not in str(result)
    # F33 certifies the resolved SELF death matter as H1 -> H8. The F30
    # invariant remains: provider rewrite cannot emit a war proposition.
    assert result['house_source'] == 'DERIVED'
    assert (result['base_house'], result['turned_house'], result['resulting_radical_house']) == (1, 8, 8)
