from services.horary.subject_entity_v2 import (
    EntityKind,
    SemanticStatusV2,
    classify_subject_entity,
    resolve_house_doctrine_v2,
)


def test_questioner_income_is_h2_and_timing_is_orthogonal():
    e = classify_subject_entity("Коли я почну заробляти онлайн?", questioner_role="CLIENT_IS_QUERENT")
    r = resolve_house_doctrine_v2(e)
    assert e.subject_kind is EntityKind.PERSON
    assert e.matter == "INCOME"
    assert e.timing_intent == "WHEN"
    assert r.resulting_radical_house == 2


def test_spouse_income_uses_engine_turned_house():
    e = classify_subject_entity(
        "Коли Даша почне заробляти онлайн?",
        questioner_role="ASTROLOGER_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        subject_name="Даша",
        relationship="SPOUSE",
    )
    r = resolve_house_doctrine_v2(e)
    assert e.subject_kind is EntityKind.PERSON
    assert r.base_house == 7
    assert r.derived_house_number == 2
    assert r.resulting_radical_house == 8


def test_child_income_uses_h5_then_h6():
    e = classify_subject_entity(
        "Коли моя дитина почне отримувати гроші?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_PERSON",
        relationship="CHILD",
    )
    r = resolve_house_doctrine_v2(e)
    assert r.base_house == 5
    assert r.resulting_radical_house == 6


def test_country_war_is_semantically_understood_but_role_gated():
    e = classify_subject_entity(
        "Чи буде війна в Німеччині у 2027 році?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_ENTITY",
    )
    r = resolve_house_doctrine_v2(e)
    assert e.subject_kind is EntityKind.COUNTRY
    assert e.matter == "ARMED_CONFLICT"
    assert e.timing_intent == "BY_DEADLINE"
    assert r.status is SemanticStatusV2.HOUSE_DOCTRINE_REQUIRES_CLARIFICATION


def test_identified_home_country_gets_explicit_h1_h7_roles():
    e = classify_subject_entity(
        "Чи буде війна в моїй країні?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_ENTITY",
    )
    r = resolve_house_doctrine_v2(e)
    assert e.subject_kind is EntityKind.COUNTRY
    assert e.entity_scope == "IDENTIFIED_HOME_SIDE"
    assert r.resulting_radical_house == 1
    assert r.role_assignments == {"identified_side": "H1", "opposing_side": "H7"}


def test_neutral_country_conflict_requires_role_clarification():
    e = classify_subject_entity(
        "Чи буде війна між Францією та Іспанією?",
        questioner_role="CLIENT_IS_QUERENT",
        subject_mode="OTHER_ENTITY",
    )
    assert e.entity_scope == "NEUTRAL_THIRD_PARTIES"
    assert resolve_house_doctrine_v2(e).status is SemanticStatusV2.HOUSE_DOCTRINE_REQUIRES_CLARIFICATION


def test_war_context_does_not_replace_property_or_relocation_matter():
    p = classify_subject_entity("Чи постраждає моя квартира через війну?", questioner_role="CLIENT_IS_QUERENT", subject_mode="OTHER_ENTITY")
    t = classify_subject_entity("Чи доведеться мені виїхати через війну?", questioner_role="CLIENT_IS_QUERENT", subject_mode="QUESTIONER")
    assert p.subject_kind is EntityKind.PROPERTY and p.matter == "PROPERTY_SAFETY_OR_DAMAGE"
    assert t.subject_kind is EntityKind.PERSON and t.matter == "RELOCATION"


def test_spouse_career_is_turned_from_h7_to_h4():
    e = classify_subject_entity("Чи втратить чоловік роботу через війну?", questioner_role="CLIENT_IS_QUERENT", subject_mode="OTHER_PERSON", relationship="SPOUSE")
    r = resolve_house_doctrine_v2(e)
    assert e.matter == "CAREER" and "ARMED_CONFLICT" in e.context
    assert (r.base_house, r.derived_house_number, r.resulting_radical_house) == (7, 10, 4)


def test_non_certified_turned_matters_fail_closed():
    for question, relationship in [("Чи отримає чоловік спадщину?", "SPOUSE"), ("Чи повернуть чоловікові борг?", "SPOUSE"), ("Чи виграє чоловік суд?", "SPOUSE")]:
        e = classify_subject_entity(question, questioner_role="CLIENT_IS_QUERENT", subject_mode="OTHER_PERSON", relationship=relationship)
        r = resolve_house_doctrine_v2(e)
        assert r.status is SemanticStatusV2.HOUSE_DOCTRINE_UNRESOLVED
        assert r.resulting_radical_house is None
    sibling = resolve_house_doctrine_v2(classify_subject_entity("Чи одружиться брат?", questioner_role="CLIENT_IS_QUERENT", subject_mode="OTHER_PERSON", relationship="SIBLING"))
    assert sibling.status is SemanticStatusV2.READY


def test_c4215d_approved_person_matrix():
    cases = [
        ("Чи покращиться здоров'я чоловіка?", "SPOUSE", "HEALTH", 7, 6, 12),
        ("Чи одужає моя дитина?", "CHILD", "HEALTH", 5, 6, 10),
        ("Чи продасть чоловік свою квартиру?", "SPOUSE", "PROPERTY_SALE", 7, 4, 10),
        ("Чи купить моя донька квартиру?", "CHILD", "PROPERTY_PURCHASE", 5, 4, 8),
        ("Чи будуть стосунки у моєї доньки?", "CHILD", "RELATIONSHIP", 5, 7, 11),
        ("Чи переїде чоловік до іншої країни?", "SPOUSE", "RELOCATION", 7, 9, 3),
    ]
    for question, relationship, matter, base, relative, radical in cases:
        entity = classify_subject_entity(question, questioner_role="CLIENT_IS_QUERENT", subject_mode="OTHER_PERSON", relationship=relationship)
        result = resolve_house_doctrine_v2(entity)
        assert entity.matter == matter
        assert (result.base_house, result.derived_house_number, result.resulting_radical_house) == (base, relative, radical)
