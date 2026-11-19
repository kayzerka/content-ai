"""Compositional semantic regressions: real classifiers/resolvers, no database."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routes.horary_api import router
from services.horary.clarification import SEMANTIC_CLARIFICATION_PROMPT
from services.horary.house_assistant import recommendation_from_subject_entity_v21
from services.horary.subject_entity_v21 import (
    EntityRefV21, SubjectEntityV21, V21SemanticStatus,
    classify_subject_entity_v21, merge_conflict_clarification,
)


def participants(entity):
    return {p.name for p in (entity.primary_subject, entity.counterparty) if p and p.name}


def territory(name):
    return SubjectEntityV21(
        questioner={'perspective': 'UNRESOLVED'},
        primary_subject=EntityRefV21(kind='COUNTRY', name=name, role='TERRITORY'),
        object_entity=EntityRefV21(kind='PUBLIC_EVENT', role='ARMED_CONFLICT'),
        matter='ARMED_CONFLICT', proposition_type='WAR_ON_TERRITORY', timing_intent='NONE',
    )


def test_exact_attack_participants_survive_lossy_territory_rewrite():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину у 2027 році?')
    lossy = classify_subject_entity_v21('Чи почнеться війна на території Німеччини у 2027 році?')
    assert participants(lossy) == {'Germany'}  # The observed loss boundary.
    merged = merge_conflict_clarification(original, lossy, 'Війна на території')
    assert participants(merged) == {'Russia', 'Germany'}
    assert merged.conflict_subtype == 'WAR_ON_TERRITORY'
    assert merged.event_location.name == 'Germany'
    assert merged.primary_subject.role == 'ATTACKER'
    assert merged.counterparty.role == 'DEFENDER'
    assert merged.proposition_type == original.proposition_type == 'FOREIGN_ATTACK_ON_COUNTRY'
    rec = recommendation_from_subject_entity_v21(merged)
    assert rec.semantic_status == 'HOUSE_BINDING_READY'
    assert [(b['entity'], b['radical_house']) for b in rec.role_bindings] == [('Germany', 10), ('Russia', 7)]
    assert rec.resulting_radical_house is None


@pytest.mark.parametrize('a,b', [('Orion Federation', 'Vega Republic'), ('Сторона Альфа', 'Сторона Бета')])
@pytest.mark.parametrize('proposition,roles', [
    ('FOREIGN_ATTACK_ON_COUNTRY', ('ATTACKER', 'DEFENDER')),
    ('ARMED_CONTACT_BETWEEN_SIDES', ('HOME_SIDE', 'OPPOSING_SIDE')),
])
def test_arbitrary_participant_semantics_preserved_without_question_matching(a, b, proposition, roles):
    # Construct semantic entities directly: no sentence/country lookup can make
    # this invariant pass. The old side roles, not place names, own binding.
    original = SubjectEntityV21(
        questioner={'perspective': 'UNRESOLVED'},
        primary_subject=EntityRefV21(kind='COUNTRY', name=a, role=roles[0], proposition_role='CONFLICT_SIDE'),
        counterparty=EntityRefV21(kind='COUNTRY', name=b, role=roles[1], proposition_role='CONFLICT_SIDE'),
        matter='ARMED_CONFLICT', proposition_type=proposition,
        timing_intent='BY_DEADLINE', timing_qualifier='2031',
    )
    location = b if roles[1] == 'DEFENDER' else a
    merged = merge_conflict_clarification(original, territory(location), 'Бойові дії на території')
    assert participants(merged) == {a, b}
    assert (merged.primary_subject, merged.counterparty) == (original.primary_subject, original.counterparty)
    assert merged.conflict_subtype == 'WAR_ON_TERRITORY'
    assert merged.event_location.name == location
    assert (merged.timing_intent, merged.timing_qualifier) == ('BY_DEADLINE', '2031')
    rec = recommendation_from_subject_entity_v21(merged)
    assert rec.semantic_status == 'HOUSE_BINDING_READY'
    if proposition == 'ARMED_CONTACT_BETWEEN_SIDES':
        assert [(b['entity'], b['radical_house']) for b in rec.role_bindings] == [(a, 1), (b, 7), (a, 10)]
    else:
        assert [(binding['entity'], binding['radical_house']) for binding in rec.role_bindings] == [(b, 10), (a, 7)]


@pytest.mark.parametrize('answer', [
    'Я помилився: не Росія, а Франція нападе на Німеччину.',
    'Чи нападе Франція на Німеччину?',
])
def test_explicit_replacement_does_not_resurrect_old_attacker(answer):
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину у 2027 році?')
    replacement = classify_subject_entity_v21('Чи нападе Франція на Німеччину?')
    merged = merge_conflict_clarification(original, replacement, answer)
    assert participants(merged) == {'France', 'Germany'}
    assert merged.timing_qualifier == '2027'
    assert 'Russia' not in merged.model_dump_json()
    assert recommendation_from_subject_entity_v21(merged).semantic_status == 'HOUSE_BINDING_READY'


def test_explicit_removal_does_not_resurrect_old_participant():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    candidate = classify_subject_entity_v21('Чи буде війна на території Німеччини?')
    merged = merge_conflict_clarification(original, candidate, 'Без Росії. Чи буде війна на території Німеччини?')
    assert participants(merged) == {'Germany'}
    assert recommendation_from_subject_entity_v21(merged).semantic_status == 'HOUSE_DOCTRINE_UNRESOLVED'


@pytest.mark.parametrize('old,new', [('Russia', 'France'), ('Orion', 'Vega')])
def test_short_correction_replaces_only_one_participant_even_if_rewrite_is_lossy(old, new):
    original = SubjectEntityV21(
        questioner={'perspective': 'UNRESOLVED'},
        primary_subject=EntityRefV21(kind='COUNTRY', name=old, role='ATTACKER'),
        counterparty=EntityRefV21(kind='COUNTRY', name='Target', role='DEFENDER'),
        matter='ARMED_CONFLICT', proposition_type='FOREIGN_ATTACK_ON_COUNTRY', timing_intent='NONE',
    )
    merged = merge_conflict_clarification(original, territory('Target'), f'Not {old}, but {new}')
    assert participants(merged) == {new, 'Target'}
    assert merged.primary_subject.role == 'ATTACKER'
    assert merged.counterparty == original.counterparty


def test_short_correction_uses_existing_semantic_aliases():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    merged = merge_conflict_clarification(original, territory('Germany'), 'Не Росія, а Франція.')
    assert participants(merged) == {'France', 'Germany'}


def test_rewriter_cannot_invent_replacement_or_certified_roles():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    invented = classify_subject_entity_v21('Чи нападе Франція на Німеччину?')
    merged = merge_conflict_clarification(original, invented, 'Війна на території')
    assert participants(merged) == {'Russia', 'Germany'}
    assert merged.semantic_status == V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED
    assert merged.confidence == 'AMBIGUOUS'
    assert recommendation_from_subject_entity_v21(merged).role_bindings == []


def test_territory_is_an_event_location_not_a_replacement_participant():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    candidate = classify_subject_entity_v21('Чи буде війна на території Франції?')
    merged = merge_conflict_clarification(original, candidate, 'Війна на території Франції')
    assert participants(merged) == {'Russia', 'Germany'}
    assert merged.event_location.name == 'France'


def test_rewriter_cannot_flip_established_attack_direction():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    reversed_roles = classify_subject_entity_v21('Чи нападе Німеччина на Росію?')
    merged = merge_conflict_clarification(original, reversed_roles, 'У 2028 році')
    assert merged.primary_subject == original.primary_subject
    assert merged.counterparty == original.counterparty
    assert merged.timing_qualifier == '2028'


def test_unparsed_correction_does_not_inherit_certified_roles():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    candidate = classify_subject_entity_v21('Чи нападе Франція на Німеччину?')
    merged = merge_conflict_clarification(original, candidate, 'Не напад, а внутрішній конфлікт')
    assert merged.confidence == 'AMBIGUOUS'
    assert not recommendation_from_subject_entity_v21(merged).role_bindings


@pytest.mark.parametrize('answer', ['Громадянська війна', 'Не напад, а громадянська війна'])
def test_incompatible_subtype_preserves_identities_but_withdraws_external_roles(answer):
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    candidate = classify_subject_entity_v21('Чи буде громадянська війна в Німеччині?')
    merged = merge_conflict_clarification(original, candidate, answer)
    assert participants(merged) == {'Russia', 'Germany'}
    assert merged.confidence == 'AMBIGUOUS'
    assert merged.primary_subject.role != 'ATTACKER'
    assert not recommendation_from_subject_entity_v21(merged).role_bindings


def test_missing_home_perspective_is_not_inferred_from_territory():
    original = classify_subject_entity_v21('Чи буде війна між Росією та Німеччиною?')
    merged = merge_conflict_clarification(original, territory('Germany'), 'Війна на території')
    assert participants(merged) == {'Russia', 'Germany'}
    assert merged.semantic_status == V21SemanticStatus.PERSPECTIVE_REQUIRED
    assert not recommendation_from_subject_entity_v21(merged).role_bindings


def test_single_country_territory_stays_uncertified():
    original = classify_subject_entity_v21('Чи буде війна в Німеччині?')
    candidate = classify_subject_entity_v21('Чи буде війна на території Німеччини?')
    merged = merge_conflict_clarification(original, candidate, 'Війна на території')
    assert merged == candidate
    assert recommendation_from_subject_entity_v21(merged).semantic_status == 'HOUSE_DOCTRINE_UNRESOLVED'


def test_omitted_and_explicitly_changed_deadlines():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину у 2027 році?')
    assert merge_conflict_clarification(original, territory('Germany'), 'Війна на території').timing_qualifier == '2027'
    assert merge_conflict_clarification(original, territory('Germany'), 'Війна на території у 2028 році').timing_qualifier == '2028'


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    # This endpoint uses neither service: sentinels satisfy only the lifecycle
    # guard. No database creation, migration, mutation or chart execution.
    app.state.horary_worker = object()
    app.state.horary_repository = object()
    app.state.horary_house_assistant_provider = None
    with TestClient(app) as client:
        yield client, app


class Rewrite:
    def __init__(self, text):
        self.text = text
        self.inputs = []

    def generate(self, *, system_prompt, payload):
        assert system_prompt == SEMANTIC_CLARIFICATION_PROMPT
        self.inputs.append(payload)
        return {'clarified_question': self.text, 'clarification_question': None}


def initial_scope_question(client):
    question = 'Чи нападе Росія на Німеччину у 2027 році?'
    semantics = classify_subject_entity_v21(question).model_copy(update={
        'semantic_status': V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED,
        'confidence': 'AMBIGUOUS',
    })
    # Existing structured API seam: entities/direction established, event scope
    # pending. The exact plain attack question itself is already READY today.
    payload = {'question': question, 'subject_entity_v2_1': semantics.model_dump(mode='json')}
    response = client.post('/api/horary/house-assistant', json=payload)
    assert response.status_code == 200, response.text
    rec = response.json()
    assert rec['clarification']['status'] == 'REQUIRED'
    assert 'Війна на території' in rec['clarification']['messages'][0]['text']
    return payload, rec


def test_http_lossy_rewrite_resolves_merged_structure_and_signed_context(client):
    client, app = client
    payload, rec = initial_scope_question(client)
    app.state.horary_house_assistant_provider = Rewrite('Чи почнеться війна на території Німеччини у 2027 році?')
    response = client.post('/api/horary/house-assistant', json={
        **payload, 'clarification': {'text': 'Війна на території', 'continuation_token': rec['clarification']['continuation_token']},
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['semantic_status'] == 'HOUSE_BINDING_READY'
    assert result['clarification']['status'] == 'RESOLVED'
    merged = SubjectEntityV21.model_validate(result['semantic_result'])
    assert participants(merged) == {'Russia', 'Germany'}
    assert merged.conflict_subtype == 'WAR_ON_TERRITORY'
    assert result['clarification']['clarified_question'].startswith(payload['question'])
    assert [(b['entity'], b['radical_house']) for b in result['role_bindings']] == [('Germany', 10), ('Russia', 7)]


def test_second_turn_uses_preserved_participants_and_can_explicitly_correct_them(client):
    client, app = client
    payload, rec = initial_scope_question(client)
    provider = Rewrite('Чи буде громадянська війна в Німеччині?')
    app.state.horary_house_assistant_provider = provider
    first = client.post('/api/horary/house-assistant', json={
        **payload, 'clarification': {'text': 'Громадянська війна', 'continuation_token': rec['clarification']['continuation_token']},
    })
    assert first.status_code == 200, first.text
    first = first.json()
    assert first['clarification']['status'] == 'REQUIRED'
    assert participants(SubjectEntityV21.model_validate(first['semantic_result'])) == {'Russia', 'Germany'}
    assert first['role_bindings'] == []
    assert 'Russia' in first['clarification']['messages'][-1]['text']
    provider.text = 'Чи нападе Франція на Німеччину у 2027 році?'
    second = client.post('/api/horary/house-assistant', json={
        **payload, 'clarification': {'text': 'Я помилився: Чи нападе Франція на Німеччину?', 'continuation_token': first['clarification']['continuation_token']},
    })
    assert second.status_code == 200, second.text
    second = second.json()
    assert second['clarification']['status'] == 'RESOLVED'
    assert participants(SubjectEntityV21.model_validate(second['semantic_result'])) == {'France', 'Germany'}
    assert provider.inputs[-1].previous_semantic_result['semantic_result']['counterparty']['name'] == 'Germany'


def test_new_semantic_metadata_roundtrips_without_changing_legacy_serialization():
    original = classify_subject_entity_v21('Чи нападе Росія на Німеччину?')
    assert 'conflict_subtype' not in original.model_dump(mode='json')
    assert 'event_location' not in original.model_dump(mode='json')
    merged = merge_conflict_clarification(original, territory('Germany'), 'Війна на території')
    assert SubjectEntityV21.model_validate_json(merged.model_dump_json()) == merged
