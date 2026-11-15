"""Certified public-event role→house binding and Engine diagnostics.

This module contains only the two C42.30 conditional rules.  It never
infers a house from a country name, sentence order, planets, or AI output.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from horary_engine.chart import Chart, build_chart
from horary_engine.rulership import domicile_ruler
from horary_engine.zodiac import zodiac_position

from .subject_entity_v21 import SubjectEntityV21, V21SemanticStatus


CERTIFIED_PUBLIC_EVENT_RULES = {
    "C42.30-COUNTRY-STATE-H10": {
        "role": "SUBJECT_COUNTRY",
        "house": 10,
        "condition": "explicit state-level country subject",
        "provenance": "C42.30 / William Lilly country-state signification",
    },
    "C42.30-OPEN-OPPOSITION-H7": {
        "role": "OPEN_OPPOSING_PARTY",
        "house": 7,
        "condition": "explicit open opposing party in war proposition",
        "provenance": "C42.30 / William Lilly public enemy-opposing party",
    },
}


@dataclass(frozen=True)
class PublicEventRoleBinding:
    role: str
    entity: str | None
    binding_status: str
    radical_house: int | None = None
    rule_id: str | None = None
    provenance: str = ""
    reason: str = ""


@dataclass(frozen=True)
class PublicEventSignificator:
    role: str
    entity: str | None
    house: int
    rule_id: str
    cusp_longitude: float
    cusp_sign: str
    ruler: str
    planet_longitude: float
    planet_speed: float
    retrograde: bool
    provenance: str


def _entity_name(entity: Any) -> str | None:
    return getattr(entity, "name", None) if entity is not None else None


def bind_public_event_roles(entity: SubjectEntityV21) -> tuple[PublicEventRoleBinding, ...]:
    """Bind only roles whose proposition-specific conditions are certified."""
    if entity.semantic_status is V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED:
        return ()
    family = entity.proposition_type
    bindings: list[PublicEventRoleBinding] = []

    if family == "WAR_STATE_INVOLVEMENT" and entity.primary_subject.role == "SUBJECT_COUNTRY":
        bindings.append(PublicEventRoleBinding(
            role="SUBJECT_COUNTRY", entity=_entity_name(entity.primary_subject),
            binding_status="CERTIFIED_ROLE_HOUSE_BOUND", radical_house=10,
            rule_id="C42.30-COUNTRY-STATE-H10",
            provenance="C42.30; C42.30-COUNTRY-STATE-H10",
        ))
    elif family in {"FOREIGN_ATTACK_ON_COUNTRY", "COUNTRY_ATTACKS_COUNTRY"}:
        # The semantic classifier supplies attacker/defender roles.  Role,
        # rather than country identity or sentence position, controls binding.
        if entity.counterparty and entity.counterparty.role == "DEFENDER":
            bindings.append(PublicEventRoleBinding(
                role="SUBJECT_COUNTRY", entity=_entity_name(entity.counterparty),
                binding_status="CERTIFIED_ROLE_HOUSE_BOUND", radical_house=10,
                rule_id="C42.30-COUNTRY-STATE-H10",
                provenance="C42.30; defender explicitly reconstructed as state subject",
            ))
        if entity.primary_subject.role == "ATTACKER":
            bindings.append(PublicEventRoleBinding(
                role="OPEN_OPPOSING_PARTY", entity=_entity_name(entity.primary_subject),
                binding_status="CERTIFIED_ROLE_HOUSE_BOUND", radical_house=7,
                rule_id="C42.30-OPEN-OPPOSITION-H7",
                provenance="C42.30; explicit attacker/open opposing party",
            ))
    elif family == "CIVIL_WAR_IN_COUNTRY":
        if entity.primary_subject.role == "SUBJECT_COUNTRY":
            bindings.append(PublicEventRoleBinding(
                role="SUBJECT_COUNTRY", entity=_entity_name(entity.primary_subject),
                binding_status="CERTIFIED_ROLE_HOUSE_BOUND", radical_house=10,
                rule_id="C42.30-COUNTRY-STATE-H10",
                provenance="C42.30; state-level subject condition",
            ))
        bindings.append(PublicEventRoleBinding(
            role="INTERNAL_OPPOSITION", entity=None,
            binding_status="ROLE_HOUSE_DOCTRINE_UNRESOLVED",
            reason="No certified internal-opposition house; H7 not inferred.",
        ))
    else:
        role = entity.primary_subject.role or entity.primary_subject.kind
        bindings.append(PublicEventRoleBinding(
            role=role, entity=_entity_name(entity),
            binding_status="ROLE_HOUSE_DOCTRINE_UNRESOLVED",
            reason="No certified public-event rule for this role/proposition.",
        ))
    return tuple(bindings)


def binding_completeness(entity: SubjectEntityV21, bindings: tuple[PublicEventRoleBinding, ...]) -> str:
    family = entity.proposition_type
    if entity.semantic_status is V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED:
        return "PROPOSITION_CLARIFICATION_REQUIRED"
    if family in {"WAR_STATE_INVOLVEMENT"}:
        return "HOUSE_BINDING_READY" if any(b.binding_status == "CERTIFIED_ROLE_HOUSE_BOUND" for b in bindings) else "HOUSE_DOCTRINE_UNRESOLVED"
    if family in {"FOREIGN_ATTACK_ON_COUNTRY", "COUNTRY_ATTACKS_COUNTRY"}:
        return "HOUSE_BINDING_READY" if len(bindings) == 2 and all(b.binding_status == "CERTIFIED_ROLE_HOUSE_BOUND" for b in bindings) else "HOUSE_BINDING_PARTIAL"
    if family == "CIVIL_WAR_IN_COUNTRY":
        return "HOUSE_BINDING_PARTIAL"
    return "HOUSE_DOCTRINE_UNRESOLVED"


def resolve_public_event_significators(chart: Chart, bindings: tuple[PublicEventRoleBinding, ...]) -> tuple[PublicEventSignificator, ...]:
    """Resolve cusp/ruler/planet from an already-built authoritative Chart."""
    result: list[PublicEventSignificator] = []
    for binding in bindings:
        if binding.binding_status != "CERTIFIED_ROLE_HOUSE_BOUND" or binding.radical_house is None:
            continue
        house = binding.radical_house
        cusp = float(chart.cusps[house - 1])
        position = zodiac_position(cusp)
        ruler = domicile_ruler(position.sign)
        planet = chart.planets[ruler]
        result.append(PublicEventSignificator(
            role=binding.role, entity=binding.entity, house=house,
            rule_id=binding.rule_id or "", cusp_longitude=cusp,
            cusp_sign=position.sign, ruler=ruler,
            planet_longitude=planet.longitude, planet_speed=planet.speed_longitude,
            retrograde=planet.retrograde, provenance=binding.provenance,
        ))
    return tuple(result)


def fixed_diagnostic_chart() -> Chart:
    from zoneinfo import ZoneInfo
    return build_chart(
        datetime(2026, 9, 22, 12, 0, tzinfo=ZoneInfo("Europe/Berlin")),
        latitude=51.6586, longitude=6.6178,
    )


def serialize_bindings(bindings: tuple[PublicEventRoleBinding, ...]) -> list[dict[str, Any]]:
    return [asdict(item) for item in bindings]


def serialize_significators(items: tuple[PublicEventSignificator, ...]) -> list[dict[str, Any]]:
    return [asdict(item) for item in items]


def same_planet_role_collisions(items: tuple[PublicEventSignificator, ...]) -> list[dict[str, Any]]:
    """Report semantic role collisions without creating self-aspects."""
    by_planet: dict[str, list[str]] = {}
    for item in items:
        by_planet.setdefault(item.ruler, []).append(item.role)
    return [
        {"status": "SAME_PLANET_ROLE_COLLISION", "planet": planet, "roles": roles}
        for planet, roles in by_planet.items() if len(roles) > 1
    ]
