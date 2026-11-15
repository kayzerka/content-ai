"""Universal lookup for frozen, deterministic house doctrines.

The registry consumes canonical semantic entities only.  It never parses raw
question text and it never accepts house numbers from an AI provider.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .subject_entity_v21 import SubjectEntityV21


DoctrineStatus = Literal["CERTIFIED", "UNRESOLVED", "UNSUPPORTED"]


@dataclass(frozen=True)
class DoctrineBinding:
    role: str
    entity: str | None
    house: int
    rule_id: str


@dataclass(frozen=True)
class DoctrineContract:
    doctrine_id: str
    status: DoctrineStatus
    semantic_key: str
    structure: str
    proposition_types: tuple[str, ...]
    required_roles: tuple[str, ...]
    bindings: tuple[tuple[str, int, str], ...]
    perspective_required: bool
    intent_house_effects: tuple[tuple[str, str], ...] = ()
    # Optional C67 event/timing metadata.  Legacy house-only contracts remain
    # valid and are not treated as event-certified without these fields.
    event_definition: str | None = None
    event_owner: str | None = None
    allowed_perfection_routes: tuple[str, ...] = ()
    blocker_policy: tuple[str, ...] = ()
    timing_allowed: bool = False
    timing_distance_owner: str | None = None


@dataclass(frozen=True)
class DoctrineResolution:
    match: bool
    doctrine_id: str | None
    doctrine_status: DoctrineStatus
    semantic_key: str | None
    house_bindings: tuple[DoctrineBinding, ...] = ()
    perspective_required: bool = False
    clarification_required: bool = False
    apply_allowed: bool = False
    failure_reason: str | None = None


REGISTRY: tuple[DoctrineContract, ...] = (
    DoctrineContract(
        doctrine_id="C57.WAR_END_ARMED_CONFLICT_H1_H7",
        status="CERTIFIED",
        semantic_key="ARMED_CONFLICT",
        structure="TWO_SIDED_CONFLICT",
        proposition_types=("WAR_END",),
        required_roles=("HOME_SIDE", "OPPOSING_SIDE"),
        bindings=(
            ("HOME_SIDE", 1, "C42.37-CONFLICT-SIDE-H1"),
            ("OPPOSING_SIDE", 7, "C42.37-OPPOSING-SIDE-H7"),
        ),
        perspective_required=True,
        intent_house_effects=(("WAR_END", "NONE"), ("WHEN", "NONE")),
    ),
    DoctrineContract(
        doctrine_id="C40.HOUSE.FROZEN_POLICY",
        status="CERTIFIED",
        semantic_key="own project completion",
        structure="SINGLE_TARGET",
        proposition_types=("SUCCESS_OF_ACTION",),
        required_roles=("QUESTIONER",),
        bindings=(("QUESTIONER", 10, "LILLY_H10"),),
        perspective_required=False,
    ),
    # Existing C42.15D rules are registered as independent single-target
    # contracts.  They are not reinterpreted by C58; this is registry
    # provenance for already-certified semantic/matter mappings.
    DoctrineContract(
        doctrine_id="C42.15D_PERSON_CAREER_H10",
        status="CERTIFIED",
        semantic_key="CAREER",
        structure="SINGLE_TARGET",
        proposition_types=("EVENT_OCCURRENCE", "SUCCESS_OF_ACTION"),
        required_roles=("QUESTIONER",),
        bindings=(("QUESTIONER", 10, "C42.15D_PERSON_CAREER_H10"),),
        perspective_required=False,
    ),
    DoctrineContract(
        doctrine_id="C42.15D_PERSON_INCOME_H2",
        status="CERTIFIED",
        semantic_key="INCOME",
        structure="SINGLE_TARGET",
        proposition_types=("EVENT_OCCURRENCE",),
        required_roles=("QUESTIONER",),
        bindings=(("QUESTIONER", 2, "C42.15D_PERSON_INCOME_H2"),),
        perspective_required=False,
    ),
)


def _structure(entity: SubjectEntityV21) -> str:
    if entity.proposition_type == "WAR_END":
        if entity.primary_subject.role in {"HOME_SIDE", "CONFLICT_SIDE"} and entity.counterparty is not None:
            return "TWO_SIDED_CONFLICT"
        return "UNKNOWN"
    return "SINGLE_TARGET"


def _find(entity: SubjectEntityV21) -> DoctrineContract | None:
    structure = _structure(entity)
    for contract in REGISTRY:
        if (
            contract.status == "CERTIFIED"
            and entity.proposition_type in contract.proposition_types
            and entity.matter == contract.semantic_key
            and contract.structure == structure
        ):
            return contract
    return None


def resolve_doctrine(entity: SubjectEntityV21) -> DoctrineResolution:
    """Resolve a certified contract after semantic classification.

    A known C57 pair without perspective is a certified match that cannot be
    applied yet.  Unknown semantic families remain unsupported.
    """
    contract = _find(entity)
    if contract is None:
        known_semantic_family = (
            entity.semantic_status.value == "SEMANTIC_STRUCTURE_READY"
            and entity.matter != "UNRESOLVED"
        )
        return DoctrineResolution(
            match=False,
            doctrine_id=None,
            doctrine_status="UNRESOLVED" if known_semantic_family else "UNSUPPORTED",
            semantic_key=None,
            failure_reason=(
                "NO_CERTIFIED_DOCTRINE_MATCH"
                if known_semantic_family else "UNSUPPORTED_SEMANTIC_FAMILY"
            ),
        )

    role_by_entity = [
        (item.name, (item.role or item.kind))
        for item in (entity.primary_subject, entity.counterparty)
        if item is not None
    ]
    bindings: list[DoctrineBinding] = []
    missing: list[str] = []
    _missing = object()
    for role, house, rule_id in contract.bindings:
        matched = next(
            (
                (name, actual_role) for name, actual_role in role_by_entity
                if actual_role == role
                or (role == "QUESTIONER" and actual_role in {"CLIENT_IS_QUERENT", "QUESTIONER"})
            ),
            _missing,
        )
        if matched is _missing:
            missing.append(role)
        else:
            bindings.append(DoctrineBinding(role, matched[0], house, rule_id))

    if missing:
        if contract.perspective_required and "HOME_SIDE" in missing:
            return DoctrineResolution(
                match=True,
                doctrine_id=contract.doctrine_id,
                doctrine_status=contract.status,
                semantic_key=contract.semantic_key,
                perspective_required=True,
                clarification_required=True,
                failure_reason="PERSPECTIVE_REQUIRED_HOME_SIDE",
            )
        return DoctrineResolution(
            match=True,
            doctrine_id=contract.doctrine_id,
            doctrine_status=contract.status,
            semantic_key=contract.semantic_key,
            clarification_required=True,
            failure_reason="REQUIRED_ROLE_MISSING:" + ",".join(missing),
        )

    return DoctrineResolution(
        match=True,
        doctrine_id=contract.doctrine_id,
        doctrine_status=contract.status,
        semantic_key=contract.semantic_key,
        house_bindings=tuple(bindings),
        perspective_required=contract.perspective_required,
        apply_allowed=True,
    )


__all__ = [
    "DoctrineBinding", "DoctrineContract", "DoctrineResolution",
    "DoctrineStatus", "REGISTRY", "resolve_doctrine",
]
