"""C42.37 certified armed-contact occurrence boundary.

This module evaluates only the narrow H1/H7 fighting proposition when an
explicit home/querent-side perspective is present.  It never infers
directional attack, victory, timing or probability.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from horary_engine.chart import Chart
from horary_engine.chart_perfection import evaluate_chart_perfection
from horary_engine.houses import resolve_radical_house
from horary_engine.rulership import domicile_ruler
from horary_engine.significators import resolve_significators
from horary_engine.significator_aspects import resolve_significator_aspect
from horary_engine.zodiac import zodiac_position

from .public_event_binder import fixed_diagnostic_chart
from .subject_entity_v21 import SubjectEntityV21


RULE_H1 = "C42.37-CONFLICT-SIDE-H1"
RULE_H7 = "C42.37-OPPOSING-SIDE-H7"
RULE_H10 = "C42.30-COUNTRY-STATE-H10"


@dataclass(frozen=True)
class ArmedContactBinding:
    role: str
    entity: str | None
    house: int | None
    binding_status: str
    rule_id: str | None
    provenance: str


@dataclass(frozen=True)
class ArmedContactJudgment:
    proposition_family: str
    occurrence_status: str
    directional_initiation_status: str
    side_roles: tuple[dict[str, Any], ...]
    country_state_roles: tuple[dict[str, Any], ...]
    houses: dict[str, int]
    planets: dict[str, str]
    primary_route: str
    aspect: dict[str, Any] | None
    application_state: str
    angularity: str
    translation_evidence: str
    reception_evidence: str
    blocker_evidence: str
    rule_ids: tuple[str, ...]
    source_provenance: tuple[str, ...]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def bind_armed_contact_roles(entity: SubjectEntityV21) -> tuple[ArmedContactBinding, ...]:
    """Bind only explicit HOME_SIDE/CONFLICT_SIDE semantics."""
    if entity.proposition_type not in {
        "ARMED_CONTACT_BETWEEN_SIDES",
        "WAR_END",
        "FOREIGN_ATTACK_ON_COUNTRY",
        "COUNTRY_ATTACKS_COUNTRY",
        "WAR_START",
    }:
        return ()
    if entity.primary_subject.role != "HOME_SIDE" or not entity.counterparty:
        return ()
    if entity.counterparty.role != "OPPOSING_SIDE":
        return ()
    result = [
        ArmedContactBinding("CONFLICT_SIDE", entity.primary_subject.name, 1,
                            "CERTIFIED_ROLE_HOUSE_BOUND", RULE_H1,
                            "C42.36/C42.37; explicit HOME_SIDE and Lilly CA II Ch. LVII"),
        ArmedContactBinding("OPPOSING_SIDE", entity.counterparty.name, 7,
                            "CERTIFIED_ROLE_HOUSE_BOUND", RULE_H7,
                            "C42.36/C42.37; explicit opposing side and Lilly CA II Ch. LVII"),
    ]
    # Preserve the independent country/state role without making it part of
    # the H1/H7 occurrence route.
    result.append(ArmedContactBinding(
        "COUNTRY_STATE", entity.primary_subject.name, 10,
        "CERTIFIED_ROLE_HOUSE_BOUND", RULE_H10,
        "C42.30 country/state rule; supporting role only",
    ))
    return tuple(result)


def resolve_armed_contact_significators(chart: Chart, bindings: tuple[ArmedContactBinding, ...]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for b in bindings:
        if b.house is None or b.binding_status != "CERTIFIED_ROLE_HOUSE_BOUND":
            continue
        cusp = float(chart.cusps[b.house - 1])
        sign = zodiac_position(cusp).sign
        ruler = domicile_ruler(sign)
        p = chart.planets[ruler]
        result[b.role] = {
            "role": b.role, "entity": b.entity, "house": b.house,
            "rule_id": b.rule_id, "cusp_longitude": cusp, "cusp_sign": sign,
            "ruler": ruler, "planet_longitude": p.longitude,
            "planet_speed": p.speed_longitude, "retrograde": p.retrograde,
            "provenance": b.provenance,
        }
    return result


def evaluate_armed_contact(chart: Chart, bindings: tuple[ArmedContactBinding, ...]) -> ArmedContactJudgment:
    """Evaluate only source-supported direct H1/H7 occurrence evidence."""
    sides = [b for b in bindings if b.role in {"CONFLICT_SIDE", "OPPOSING_SIDE"}]
    country = [b for b in bindings if b.role == "COUNTRY_STATE"]
    resolved = resolve_armed_contact_significators(chart, bindings)
    h1 = resolved.get("CONFLICT_SIDE")
    h7 = resolved.get("OPPOSING_SIDE")
    common = dict(
        proposition_family="ARMED_CONTACT_BETWEEN_SIDES",
        directional_initiation_status="NOT_CERTIFIED",
        side_roles=tuple(asdict(b) for b in sides),
        country_state_roles=tuple(asdict(b) for b in country),
        houses={k: v["house"] for k, v in resolved.items()},
        planets={k: v["ruler"] for k, v in resolved.items()},
        primary_route="L1_L7_ARMED_CONTACT",
        angularity="CONJUNCTION_REQUIRES_ANGLE; SQUARE_OPPOSITION_NO_ADDITIONAL_ANGULARITY_CERTIFIED",
        translation_evidence="NOT_EVALUATED_DIRECT_ROUTE",
        reception_evidence="ENGINE_EVIDENCE_ONLY; NO_GENERAL_REQUIREMENT",
        blocker_evidence="ENGINE_PERFECTION_BOUNDARY",
        rule_ids=tuple(b.rule_id for b in bindings if b.rule_id),
        source_provenance=("LILLY_CA_II_CHAPTER_LVII", "C42.36", "C42.37"),
    )
    if h1 is None or h7 is None:
        return ArmedContactJudgment(**common, occurrence_status="NOT_EVALUABLE",
                                    aspect=None, application_state="NOT_REACHED",
                                    reason="Explicit HOME_SIDE/OPPOSING_SIDE binding is required.")
    if h1["ruler"] == h7["ruler"]:
        return ArmedContactJudgment(**common, occurrence_status="NOT_EVALUABLE",
                                    aspect=None, application_state="SAME_PLANET_ROLE_COLLISION",
                                    reason="Distinct roles share a ruler; no self-aspect is manufactured.")
    signs = [zodiac_position(float(c)).sign for c in chart.cusps]
    sigs = resolve_significators(signs, resolve_radical_house(7))
    relationship = resolve_significator_aspect(chart, sigs)
    geometry = relationship.geometry.to_dict() if relationship.geometry else None
    motion = relationship.motion.to_dict() if relationship.motion else None
    if geometry is None or motion is None or geometry["aspect_name"] not in {"CONJUNCTION", "SQUARE", "OPPOSITION"}:
        return ArmedContactJudgment(**common, occurrence_status="NOT_EVALUABLE",
                                    aspect=geometry, application_state=(motion or {}).get("state", "NO_PERFECTION"),
                                    reason="No source-certified direct conjunction, square or opposition route.")
    if motion["state"] != "APPLYING":
        return ArmedContactJudgment(**common, occurrence_status="NOT_EVALUABLE",
                                    aspect={"geometry": geometry, "motion": motion}, application_state=motion["state"],
                                    reason="Separating or non-applying contact does not establish a future occurrence YES.")
    # Existing Engine orb/interference gates remain authoritative.  A future
    # mathematical contact outside the certified direct candidate is evidence,
    # not a judgment.
    perfection = evaluate_chart_perfection(chart, sigs).to_dict()
    direct = perfection.get("direct") or {}
    if not direct.get("direct_perfection_verified", False):
        return ArmedContactJudgment(**common, occurrence_status="NOT_EVALUABLE",
                                    aspect={"geometry": geometry, "motion": motion}, application_state=motion["state"],
                                    reason="Applying geometry exists, but Engine direct-perfection certification did not pass.")
    return ArmedContactJudgment(**common, occurrence_status="ARMED_CONTACT_YES",
                                aspect={"geometry": geometry, "motion": motion}, application_state=motion["state"],
                                reason="Certified H1/H7 direct occurrence evidence; directional initiation remains uncertified.")


__all__ = ["bind_armed_contact_roles", "resolve_armed_contact_significators", "evaluate_armed_contact", "ArmedContactJudgment"]
