"""Universal Subject/Entity Contract V2.

This module is a typed semantic boundary.  It classifies who/what a question
is about and dispatches only to already reviewed house rules.  It never
calculates a chart or invents a house.
"""
from __future__ import annotations

from enum import StrEnum
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EntityKind(StrEnum):
    PERSON = "PERSON"
    COUNTRY = "COUNTRY"
    PLACE = "PLACE"
    CITY = "CITY"
    REGION = "REGION"
    ORGANIZATION = "ORGANIZATION"
    COMPANY = "COMPANY"
    GOVERNMENT = "GOVERNMENT"
    PUBLIC_AUTHORITY = "PUBLIC_AUTHORITY"
    PROPERTY = "PROPERTY"
    HOME = "HOME"
    LAND = "LAND"
    JOB = "JOB"
    CAREER = "CAREER"
    MONEY = "MONEY"
    INCOME = "INCOME"
    DEBT = "DEBT"
    LEGAL_MATTER = "LEGAL_MATTER"
    COURT_CASE = "COURT_CASE"
    TRAVEL = "TRAVEL"
    EDUCATION = "EDUCATION"
    HEALTH = "HEALTH"
    RELATIONSHIP = "RELATIONSHIP"
    LOST_OBJECT = "LOST_OBJECT"
    EVENT = "EVENT"
    PUBLIC_EVENT = "PUBLIC_EVENT"
    ELECTION = "ELECTION"
    ARMED_CONFLICT = "ARMED_CONFLICT"
    TREATY = "TREATY"
    OTHER = "OTHER"


class SubjectModeV2(StrEnum):
    QUESTIONER = "QUESTIONER"
    OTHER_PERSON = "OTHER_PERSON"
    OTHER_ENTITY = "OTHER_ENTITY"


class SemanticStatusV2(StrEnum):
    READY = "HOUSE_RECOMMENDATION_READY"
    HOUSE_DOCTRINE_REQUIRES_CLARIFICATION = "HOUSE_DOCTRINE_REQUIRES_CLARIFICATION"
    HOUSE_DOCTRINE_UNRESOLVED = "HOUSE_DOCTRINE_UNRESOLVED"
    SEMANTICALLY_UNCLEAR = "SEMANTICALLY_UNCLEAR"
    PERSPECTIVE_REQUIRED = "PERSPECTIVE_REQUIRED"
    UNSUPPORTED = "UNSUPPORTED"


class SubjectEntityV2(BaseModel):
    """Frozen, hash-compatible semantic record for new analyses."""

    # JSON transport uses enum strings/lists; Pydantic performs the typed
    # boundary conversion while extra fields remain forbidden.
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = "SUBJECT_ENTITY_V2"
    questioner: dict[str, Any]
    subject_kind: EntityKind
    subject_name: str | None = None
    subject_role: str | None = None
    relationship_to_questioner: str | None = None
    entity_scope: str | None = None
    entity_reference: str | None = None
    matter: str
    proposition_type: str
    timing_intent: str
    timing_qualifier: str | None = None
    explicit: bool = True
    source: str = "EXPLICIT_OR_SEMANTIC_CLASSIFICATION"
    confidence_class: str = "DETERMINISTIC"
    reason_codes: tuple[str, ...] = ()
    semantic_status: SemanticStatusV2 = SemanticStatusV2.READY
    context: tuple[str, ...] = ()


class HouseDoctrineV2Result(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: SemanticStatusV2
    doctrine_family: str
    doctrine_version: str
    questioner_role: str
    subject_kind: EntityKind
    subject_role: str | None = None
    matter: str
    base_house: int | None = Field(default=None, ge=1, le=12)
    derived_house_number: int | None = Field(default=None, ge=1, le=12)
    resulting_radical_house: int | None = Field(default=None, ge=1, le=12)
    role_assignments: dict[str, str] = Field(default_factory=dict)
    reason_codes: tuple[str, ...] = ()
    provenance: tuple[str, ...] = ()
    explanation: str = ""


_COUNTRIES = {"німеччин": "Germany", "герман": "Germany", "франці": "France", "іспан": "Spain", "україн": "Ukraine"}

# C42.15D project-certified person doctrine.  This is the single runtime
# table consumed by the dispatcher; it contains no resulting-house constants.
PERSON_BASE_HOUSES = {
    "QUESTIONER": 1, "SPOUSE": 7, "CHILD": 5,
    # C42.23 explicit kinship certification, sourced to Lilly's family-house
    # doctrine and constrained to named kinship roles.
    "MOTHER": 10, "FATHER": 4, "BROTHER": 3, "SISTER": 3, "SIBLING": 3, "FRIEND": 11,
}
PERSON_BASE_RULE_IDS = {
    "QUESTIONER": "C42.6A_BASE_QUESTIONER_H1",
    "SPOUSE": "C42.6A_BASE_SPOUSE_H7",
    "CHILD": "C42.6A_BASE_CHILD_H5",
    "MOTHER": "C42.23_BASE_MOTHER_H10",
    "FATHER": "C42.23_BASE_FATHER_H4",
    "BROTHER": "C42.23_BASE_BROTHER_H3",
    "SISTER": "C42.23_BASE_SISTER_H3",
    "SIBLING": "C42.23_BASE_SIBLING_H3",
    "FRIEND": "C42.24_BASE_FRIEND_H11",
}
PERSON_MATTER_RELATIVE_HOUSES = {
    # C154-F33 production contract: death is the eighth house from the
    # certified subject base.  This is a relative matter only; it never
    # supplies a base house or a fallback for an unresolved person.
    "DEATH": (8, "C154_F33_DERIVED_DEATH_HOUSE_V1"),
    "INCOME": (2, "C42.15D_PERSON_INCOME_H2"),
    "CAREER": (10, "C42.15D_PERSON_CAREER_H10"),
    "PROPERTY": (4, "C42.15D_PERSON_PROPERTY_H4"),
    "PROPERTY_PURCHASE": (4, "C42.15D_PERSON_PROPERTY_PURCHASE_H4"),
    "PROPERTY_SALE": (4, "C42.15D_PERSON_PROPERTY_SALE_H4"),
    "EDUCATION": (9, "C42.15D_PERSON_EDUCATION_H9"),
    "FOREIGN_TRAVEL": (9, "C42.15D_PERSON_FOREIGN_TRAVEL_H9"),
    "RELOCATION": (9, "C42.15D_PERSON_RELOCATION_H9"),
    "RELATIONSHIP": (7, "C42.15D_PERSON_RELATIONSHIP_H7"),
    "HEALTH": (6, "C42.15D_PERSON_HEALTH_H6"),
}


def _timing(text: str) -> tuple[str, str | None]:
    if re.search(r"як довго|скільки часу триват|на який період|протягом", text, re.I):
        return "DURATION", None
    if re.search(r"через скільки|як скоро|скільки чекати", text, re.I):
        return "TIME_UNTIL", None
    if re.search(r"до\s+(?:кінця|\d{1,2}\s+\w+)|у\s+20\d{2}|цього року", text, re.I):
        m = re.search(r"20\d{2}", text)
        return "BY_DEADLINE", m.group(0) if m else None
    if re.search(r"коли|коли саме|коли відбуд", text, re.I):
        return "WHEN", None
    return "NONE", None


def classify_subject_entity(question: str, *, questioner_role: str = "UNRESOLVED", subject_mode: str = "QUESTIONER", subject_name: str | None = None, relationship: str | None = None, semantic_hint: str | None = None) -> SubjectEntityV2:
    """Deterministic baseline classifier used to validate semantic AI output."""
    text = question.strip()
    low = text.casefold()
    timing, qualifier = _timing(text)
    context: list[str] = []
    if re.search(r"війн|військ|збройн|конфлікт|напад", low):
        context.append("ARMED_CONFLICT")
    if subject_mode == "OTHER_PERSON" or relationship:
        # Identity/relationship is authoritative for the entity kind.  Matter
        # is still classified from the wording below; a name alone never
        # selects a house.
        kind = EntityKind.PERSON
        if re.search(r"помр|помер|здохн|сдохн|смерт|помират|помру|die|death|died", low):
            matter = "DEATH"
        elif re.search(r"суд|позов|справ[аи]|юрист|судит", low):
            matter = "LEGAL_OUTCOME"
        elif re.search(r"робот|кар'єр|професі|звільн|підвищ", low):
            matter = "CAREER"
        elif re.search(r"зароб|дохід|грош|оплат|платіж", low):
            matter = "INCOME"
        elif re.search(r"здоров|хвор|лікар|лікуван|одуж|виліку", low):
            matter = "HEALTH"
        elif re.search(r"поїд.*(?:за кордон|закордон)|переїд.*(?:за кордон|закордон)", low):
            matter = "FOREIGN_TRAVEL" if re.search(r"поїд", low) else "RELOCATION"
        elif re.search(r"вступ|університет|навчан|освіт", low):
            matter = "EDUCATION"
        elif re.search(r"переїх|переїзд|іншої країни", low):
            matter = "RELOCATION"
        elif re.search(r"поїх|подорож|за кордон|закордон", low):
            matter = "FOREIGN_TRAVEL"
        elif re.search(r"майн|квартир|будин|земл", low):
            matter = "PROPERTY_SALE" if re.search(r"прод", low) else "PROPERTY_PURCHASE" if re.search(r"куп", low) else "PROPERTY"
        elif re.search(r"одруж|шлюб|стосунк|відносин|партнер", low):
            matter = "RELATIONSHIP"
        else:
            matter = "UNRESOLVED"
    elif re.search(r"помр|помер|здохн|сдохн|смерт|помират|помру|die|death|died", low):
        kind, matter = EntityKind.PERSON, "DEATH"
    elif re.search(r"квартир|будин|дім|земл|нерухом|ремонт", low) and context:
        kind, matter = EntityKind.PROPERTY, "PROPERTY_SAFETY_OR_DAMAGE"
    elif re.search(r"виїх|переїд|переїх|поїх|подорож|еміграц", low) and context:
        kind, matter = EntityKind.TRAVEL, "RELOCATION" if re.search(r"переїх|виїх|еміграц", low) else "FOREIGN_TRAVEL"
    elif re.search(r"чолов|дружин|партнер|він\b|вона\b", low) and re.search(r"робот|зароб|дохід|гроші|кар'єр", low):
        kind, matter = EntityKind.PERSON, "CAREER" if re.search(r"робот|кар'єр", low) else "INCOME"
    elif context and (country := next((v for k, v in _COUNTRIES.items() if k in low), None)):
        kind, matter, subject_name = EntityKind.COUNTRY, "ARMED_CONFLICT", subject_name or country
    elif context and re.search(r"мо(їй|ю) країні|нашій країні|там,? де я живу", low):
        kind, matter, subject_name = EntityKind.COUNTRY, "ARMED_CONFLICT", subject_name or "IDENTIFIED_HOME_COUNTRY"
    elif re.search(r"компан|підприєм|google|організаці", low):
        kind, matter = EntityKind.COMPANY if re.search(r"компан|підприєм|google", low) else EntityKind.ORGANIZATION, "PROFITABILITY" if re.search(r"прибут|дохід", low) else "EMPLOYMENT"
    elif re.search(r"суд|позов|справ[аи]|юрист", low):
        kind, matter = EntityKind.COURT_CASE, "LEGAL_OUTCOME"
    elif re.search(r"університет|іспит|навчан|вступ", low):
        kind, matter = EntityKind.EDUCATION, "EDUCATION"
    elif re.search(r"загуб|втрачен|знайд.*(?:телефон|каблуч|документ)", low):
        kind, matter = EntityKind.LOST_OBJECT, "RECOVERY"
    elif re.search(r"квартир|будин|дім|земл|нерухом", low):
        kind, matter = EntityKind.PROPERTY, "PROPERTY_SALE" if re.search(r"прод", low) else "PROPERTY_PURCHASE" if re.search(r"куп", low) else "PROPERTY"
    elif re.search(r"здоров|хвор|лікуван|одуж|виліку", low):
        kind, matter = EntityKind.PERSON, "HEALTH"
    elif re.search(r"університет|іспит|навчан|вступ|освіт", low):
        kind, matter = EntityKind.EDUCATION, "EDUCATION"
    elif re.search(r"переїд|переїх|переїзд|іншої країни|за кордон|закордон", low):
        kind, matter = EntityKind.TRAVEL, "RELOCATION" if re.search(r"переїд|переїх|переїзд", low) else "FOREIGN_TRAVEL"
    elif re.search(r"робот|кар'єр|підвищ|звільн", low):
        kind, matter = EntityKind.CAREER, "CAREER"
    elif re.search(r"грош|зароб|дохід|оплат|борг|платіж", low):
        kind, matter = EntityKind.MONEY, "INCOME" if re.search(r"зароб|дохід", low) else "MONEY"
    elif re.search(r"одруж|шлюб|стосунк|відносин|партнер", low):
        kind, matter = EntityKind.RELATIONSHIP, "RELATIONSHIP"
    else:
        kind, matter = (EntityKind.PERSON, "UNRESOLVED") if subject_mode == "QUESTIONER" else (EntityKind.OTHER, "UNRESOLVED")
    if subject_mode == "QUESTIONER":
        kind = EntityKind.PERSON
        subject_name = subject_name or "QUESTIONER"
    elif subject_mode == "OTHER_ENTITY" and semantic_hint and not subject_name:
        subject_name = semantic_hint.strip()
    proposition = "EVENT_OCCURRENCE" if re.search(r"чи |коли |чи буде|чи почн", low) else "OUTCOME"
    scope = None
    if kind == EntityKind.COUNTRY:
        if re.search(r"мо(їй|їй|ю) країні|там,? де я живу|нашій країні", low):
            scope = "IDENTIFIED_HOME_SIDE"
        elif re.search(r"між\s+франц|між\s+.*\s+та\s+", low):
            scope = "NEUTRAL_THIRD_PARTIES"
    status = SemanticStatusV2.READY if matter != "UNRESOLVED" else SemanticStatusV2.SEMANTICALLY_UNCLEAR
    if kind in {EntityKind.COUNTRY, EntityKind.PUBLIC_EVENT, EntityKind.COMPANY, EntityKind.ORGANIZATION, EntityKind.COURT_CASE, EntityKind.LOST_OBJECT}:
        status = SemanticStatusV2.HOUSE_DOCTRINE_UNRESOLVED
    if questioner_role == "UNRESOLVED":
        status = SemanticStatusV2.PERSPECTIVE_REQUIRED
    return SubjectEntityV2(questioner={"role": questioner_role, "perspective": questioner_role}, subject_kind=kind, subject_name=subject_name, subject_role=relationship or ("QUESTIONER" if subject_mode == "QUESTIONER" else None), relationship_to_questioner=relationship, entity_scope=scope, matter=matter, proposition_type=proposition, timing_intent=timing, timing_qualifier=qualifier, semantic_status=status, context=tuple(context), confidence_class="DETERMINISTIC" if matter != "UNRESOLVED" else "AMBIGUOUS", reason_codes=("TIMING_ORTHOGONAL",))


def resolve_house_doctrine_v2(entity: SubjectEntityV2, *, base_house: int | None = None) -> HouseDoctrineV2Result:
    """Dispatch only to existing certified rules; unresolved families fail closed."""
    from horary_engine.houses import resolve_turned_house
    qrole = str(entity.questioner.get("role", "UNRESOLVED"))
    if entity.semantic_status == SemanticStatusV2.PERSPECTIVE_REQUIRED:
        return HouseDoctrineV2Result(status=SemanticStatusV2.PERSPECTIVE_REQUIRED, doctrine_family="PERSPECTIVE", doctrine_version="HORARY_SUBJECT_ENTITY_V2", questioner_role=qrole, subject_kind=entity.subject_kind, matter=entity.matter, reason_codes=("QUESTIONER_REQUIRED",))
    # Only these relationship bases are certified by the existing subject
    # perspective doctrine.  A relationship name never supplies a guessed
    # base house.
    certified_bases = PERSON_BASE_HOUSES
    relationship = entity.relationship_to_questioner
    if entity.subject_kind == EntityKind.PERSON and relationship:
        base = base_house or certified_bases.get(relationship)
        relative_rule = PERSON_MATTER_RELATIVE_HOUSES.get(entity.matter)
        relative = relative_rule[0] if relative_rule else None
        if base is None:
            return HouseDoctrineV2Result(status=SemanticStatusV2.HOUSE_DOCTRINE_UNRESOLVED, doctrine_family="PERSON", doctrine_version="HORARY_SUBJECT_ENTITY_V2", questioner_role=qrole, subject_kind=entity.subject_kind, subject_role=entity.subject_role, matter=entity.matter, reason_codes=("RELATIONSHIP_BASE_HOUSE_UNCERTIFIED",))
        if relative is None:
            return HouseDoctrineV2Result(status=SemanticStatusV2.HOUSE_DOCTRINE_UNRESOLVED, doctrine_family="PERSON", doctrine_version="HORARY_SUBJECT_ENTITY_V2", questioner_role=qrole, subject_kind=entity.subject_kind, subject_role=entity.subject_role, matter=entity.matter, base_house=base, reason_codes=("MATTER_RELATIVE_HOUSE_UNCERTIFIED",))
        radical = resolve_turned_house(base, relative).radical_house
        base_rule = PERSON_BASE_RULE_IDS.get(relationship, "RELATIONSHIP_BASE_HOUSE")
        base_provenance = "C42.24_ROLE_DOCTRINE_V1" if relationship == "FRIEND" else ("C42.23_KINSHIP_DOCTRINE_V1" if relationship in {"MOTHER", "FATHER", "BROTHER", "SISTER", "SIBLING"} else "C42.6A_SUBJECT_PERSPECTIVE")
        return HouseDoctrineV2Result(status=SemanticStatusV2.READY, doctrine_family="PERSON", doctrine_version="HORARY_SUBJECT_ENTITY_V2", questioner_role=qrole, subject_kind=entity.subject_kind, subject_role=entity.subject_role, matter=entity.matter, base_house=base, derived_house_number=relative, resulting_radical_house=radical, role_assignments={"subject": f"H{base}", "subject_matter": f"{relative}th from H{base}"}, reason_codes=(base_rule, relative_rule[1], "RELATIONSHIP_BASE_HOUSE", "MATTER_RELATIVE_HOUSE", "ENGINE_TURNED_ARITHMETIC"), provenance=("C42.15D_PERSON_DOCTRINE_V1", base_provenance, "HORAR_HOUSE_SELECTION_DOCTRINE_V1"))
    questioner_relative = PERSON_MATTER_RELATIVE_HOUSES
    relative_rule = questioner_relative.get(entity.matter) if entity.subject_kind == EntityKind.PERSON else None
    house = relative_rule[0] if relative_rule else None
    if house:
        radical = resolve_turned_house(1, house).radical_house
        return HouseDoctrineV2Result(status=SemanticStatusV2.READY, doctrine_family=entity.matter, doctrine_version="HORARY_SUBJECT_ENTITY_V2", questioner_role=qrole, subject_kind=entity.subject_kind, subject_role="QUESTIONER", matter=entity.matter, base_house=1, derived_house_number=house, resulting_radical_house=radical, role_assignments={"subject": "H1", "matter": f"{house}th from H1"}, reason_codes=(relative_rule[1], "QUESTIONER_BASE_HOUSE", "ENGINE_TURNED_ARITHMETIC"), provenance=("C42.15D_PERSON_DOCTRINE_V1",))
    if entity.subject_kind in {EntityKind.COUNTRY, EntityKind.PUBLIC_EVENT}:
        if entity.entity_scope == "IDENTIFIED_HOME_SIDE":
            return HouseDoctrineV2Result(status=SemanticStatusV2.READY, doctrine_family="PUBLIC_EVENT", doctrine_version="HORARY_PUBLIC_EVENT_HOUSE_DOCTRINE_V1", questioner_role=qrole, subject_kind=entity.subject_kind, matter=entity.matter, base_house=1, resulting_radical_house=1, role_assignments={"identified_side": "H1", "opposing_side": "H7"}, reason_codes=("IDENTIFIED_HOME_SIDE",), provenance=("HORAR_PUBLIC_EVENT_HOUSE_DOCTRINE_V1",), explanation="Ідентифікована сторона питання — H1; відкрита протилежна сторона — H7.")
        return HouseDoctrineV2Result(status=SemanticStatusV2.HOUSE_DOCTRINE_REQUIRES_CLARIFICATION, doctrine_family="PUBLIC_EVENT", doctrine_version="HORARY_PUBLIC_EVENT_HOUSE_DOCTRINE_V1", questioner_role=qrole, subject_kind=entity.subject_kind, matter=entity.matter, reason_codes=("ROLE_CLARIFICATION_REQUIRED",), explanation="Потрібно визначити, з позиції якої сторони поставлено питання.")
    return HouseDoctrineV2Result(status=SemanticStatusV2.HOUSE_DOCTRINE_UNRESOLVED, doctrine_family=entity.subject_kind.value, doctrine_version="HORARY_SUBJECT_ENTITY_V2", questioner_role=qrole, subject_kind=entity.subject_kind, subject_role=entity.subject_role, matter=entity.matter, reason_codes=("NO_CERTIFIED_MAPPING",))
