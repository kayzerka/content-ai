"""Directional public-event evidence.

Certified semantic route:

    FOREIGN_ATTACK_ON_COUNTRY / COUNTRY_ATTACKS_COUNTRY
    DEFENDER -> state/country H10
    ATTACKER -> open opponent H7

Evidence only.  This module does not fabricate a final YES/NO judgment and
does not reuse the symmetric ARMED_CONTACT_BETWEEN_SIDES H1/H7 evaluator.
"""

from __future__ import annotations

from typing import Any

from horary_engine.rulership import domicile_ruler
from horary_engine.zodiac import zodiac_position


SUPPORTED_PROPOSITIONS = {
    "FOREIGN_ATTACK_ON_COUNTRY",
    "COUNTRY_ATTACKS_COUNTRY",
}


def _role(entity, role: str):
    for candidate in (
        getattr(entity, "primary_subject", None),
        getattr(entity, "counterparty", None),
    ):
        if candidate is not None and getattr(candidate, "role", None) == role:
            return candidate
    return None


def _significator(chart, semantic_entity, role: str, house: int, rule_id: str):
    cusp = float(chart.cusps[house - 1])
    sign = zodiac_position(cusp).sign
    ruler = domicile_ruler(sign)
    planet = chart.planets[ruler]

    return {
        "role": role,
        "semantic_role": semantic_entity.role,
        "entity": semantic_entity.name,
        "radical_house": house,
        "rule_id": rule_id,
        "cusp_longitude": cusp,
        "cusp_sign": sign,
        "ruler": ruler,
        "planet_longitude": planet.longitude,
        "planet_speed": planet.speed_longitude,
        "retrograde": planet.retrograde,
    }


def evaluate_directional_public_event(entity, chart) -> dict[str, Any] | None:
    if entity is None:
        return None

    if getattr(entity, "matter", None) != "ARMED_CONFLICT":
        return None

    proposition = getattr(entity, "proposition_type", None)

    if proposition not in SUPPORTED_PROPOSITIONS:
        return None

    attacker = _role(entity, "ATTACKER")
    defender = _role(entity, "DEFENDER")

    if attacker is None or defender is None:
        return None

    defender_sig = _significator(
        chart,
        defender,
        "SUBJECT_COUNTRY",
        10,
        "C42.30-COUNTRY-STATE-H10",
    )

    attacker_sig = _significator(
        chart,
        attacker,
        "OPEN_OPPOSING_PARTY",
        7,
        "C42.30-OPEN-OPPOSITION-H7",
    )

    return {
        "schema_version": "HORARY_PROPOSITION_V1",
        "proposition_family": "DIRECTIONAL_PUBLIC_EVENT",
        "proposition_type": proposition,
        "matter": entity.matter,
        "semantic_status": entity.semantic_status.value,
        "judgment_status": "NOT_CERTIFIED",
        "final_judgment": None,
        "house_route": "H10_H7_DIRECTIONAL_PUBLIC_EVENT",
        "role_bindings": [
            defender_sig,
            attacker_sig,
        ],
        "directional_public_event": {
            "defender": defender_sig,
            "attacker": attacker_sig,
        },
        "doctrine_rule_id": "C42.30_DIRECTIONAL_PUBLIC_EVENT_H10_H7",
        "doctrine_version": "C42.30",
    }
