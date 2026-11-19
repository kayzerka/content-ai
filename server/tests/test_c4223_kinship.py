import pytest

from services.horary.subject_entity_v2 import classify_subject_entity, resolve_house_doctrine_v2
from services.horary.multi_role import build_directional_proposition
from services.horary.subject_entity_v21 import classify_subject_entity_v21
from horary_engine.houses import resolve_turned_house


@pytest.mark.parametrize("relationship,base", [
    ("MOTHER", 10), ("FATHER", 4), ("BROTHER", 3),
    ("SISTER", 3), ("SIBLING", 3),
])
@pytest.mark.parametrize("matter,relative", [
    ("HEALTH", 6), ("CAREER", 10), ("INCOME", 2),
    ("EDUCATION", 9), ("RELATIONSHIP", 7), ("RELOCATION", 9),
])
def test_c4223_certified_kinship_composition(relationship, base, matter, relative):
    question = "Чи одужає родич?" if matter == "HEALTH" else "Чи знайде родич роботу?"
    entity = classify_subject_entity(
        question,
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        relationship=relationship,
    )
    entity = entity.model_copy(update={"matter": matter})
    result = resolve_house_doctrine_v2(entity)
    assert result.status.value == "HOUSE_RECOMMENDATION_READY"
    assert result.base_house == base
    assert result.derived_house_number == relative
    assert result.resulting_radical_house == resolve_turned_house(base, relative).radical_house
    assert any(code.startswith("C42.23_BASE_") for code in result.reason_codes)
    assert "C42.23_KINSHIP_DOCTRINE_V1" in result.provenance


@pytest.mark.parametrize("relationship", ["PARENT"])
def test_c4223_generic_parent_remains_fail_closed(relationship):
    entity = classify_subject_entity(
        "Чи одужає родич?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        relationship=relationship,
    )
    result = resolve_house_doctrine_v2(entity)
    assert result.status.value == "HOUSE_DOCTRINE_UNRESOLVED"


def test_c4223_brother_repayment_remains_multi_role():
    entity = classify_subject_entity_v21("Чи поверне брат мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    proposition, specs, status = build_directional_proposition(entity)
    assert status == "MULTI_ROLE_READY_FOR_EVIDENCE"
    assert proposition is not None
    roles = {role["role_id"]: role for role in specs}
    assert roles["debtor"]["base_house"] == 3
    assert resolve_turned_house(roles["debtor_resources"]["base_house"], 2).radical_house == resolve_turned_house(3, 2).radical_house
    assert proposition.judgment_status == "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED"


@pytest.mark.parametrize("question, role, matter", [
    ("Чи одужає моя мама?", "MOTHER", "HEALTH"),
    ("Чи знайде мій батько роботу?", "FATHER", "CAREER"),
    ("Коли брат почне заробляти?", "BROTHER", "INCOME"),
    ("Чи вступить сестра до університету?", "SISTER", "EDUCATION"),
    ("Чи одружиться брат?", "BROTHER", "RELATIONSHIP"),
    ("Чи переїде сестра за кордон?", "SISTER", "RELOCATION"),
    ("Чи втратить брат роботу через війну?", "BROTHER", "CAREER"),
])
def test_c4223_natural_kinship_semantics(question, role, matter):
    entity = classify_subject_entity_v21(question, questioner_role="CLIENT_IS_QUERENT")
    assert entity.primary_subject.role == role
    assert entity.matter == matter
    if "війн" in question:
        assert "ARMED_CONFLICT" in entity.context
