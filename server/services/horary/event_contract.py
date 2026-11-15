"""Canonical proposition event and timing transport.

This module only normalizes already-certified Engine evidence.  It does not
select houses, invent doctrine, or calculate astronomical positions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


CERTIFIED_EVENT_STATUSES = {"EVENT_PERFECTS", "CERTIFIED_RESULT", "YES", "ARMED_CONTACT_YES"}
TERMINAL_BLOCKERS = {"PROHIBITION", "FRUSTRATION", "REFRANATION", "FAILED_TRANSLATION", "FAILED_COLLECTION", "STATION_BEFORE_PERFECTION", "SIGN_CHANGE_BEFORE_PERFECTION"}


def normalize_blockers(value: Any) -> tuple[str, ...]:
    """Extract only explicitly named blocker evidence; unknown values fail closed."""
    found: set[str] = set()
    def walk(item: Any) -> None:
        if isinstance(item, dict):
            for key, val in item.items():
                token = str(val).upper() if isinstance(val, str) else ""
                if token in TERMINAL_BLOCKERS or token in {"INVALID_TRANSLATION_SEQUENCE", "INVALID_COLLECTION_SEQUENCE"}:
                    found.add("FAILED_TRANSLATION" if token == "INVALID_TRANSLATION_SEQUENCE" else "FAILED_COLLECTION" if token == "INVALID_COLLECTION_SEQUENCE" else token)
                walk(val)
        elif isinstance(item, (list, tuple)):
            for child in item:
                walk(child)
    walk(value)
    return tuple(sorted(found))


@dataclass(frozen=True)
class TimingEvent:
    event_id: str
    timing_event_id: str
    source_event_id: str
    proposition_family: str
    event_type: str
    perfection_route: str
    actor: str | None = None
    target: str | None = None
    actor_house: int | None = None
    target_house: int | None = None
    aspect: dict[str, Any] | None = None
    degrees_to_perfection: float | None = None
    astronomical_exact_datetime: datetime | None = None
    timing_context: dict[str, Any] = field(default_factory=dict)
    doctrine_id: str | None = None
    rule_ids: tuple[str, ...] = ()
    source_provenance: tuple[str, ...] = ()

    def __post_init__(self):
        if self.source_event_id != self.event_id:
            raise ValueError("TimingEvent source_event_id must equal event_id")
        if not self.timing_event_id.startswith(f"TIMING:{self.event_id}:"):
            raise ValueError("TimingEvent timing_event_id must be derived from event_id")


@dataclass(frozen=True)
class HoraryEvent:
    event_id: str
    proposition_family: str
    intent: str | None
    event_type: str
    event_owner: str | None
    event_target: str | None
    roles: tuple[dict[str, Any], ...] = ()
    house_bindings: tuple[dict[str, Any], ...] = ()
    significators: dict[str, Any] = field(default_factory=dict)
    doctrine_id: str | None = None
    rule_ids: tuple[str, ...] = ()
    source_provenance: tuple[str, ...] = ()
    allowed_perfection_routes: tuple[str, ...] = ()
    selected_perfection_route: str | None = None
    perfection_status: str = "NOT_EVALUABLE"
    perfection_candidate: dict[str, Any] | None = None
    blockers: tuple[str, ...] = ()
    modifiers: tuple[str, ...] = ()
    judgment_status: str = "NOT_EVALUABLE"
    judgment_reason: str = ""
    timing_allowed: bool = False
    timing_eligible: bool = False
    timing_distance_source: str | None = None
    astronomical_exact_datetime: datetime | None = None
    timing_context: dict[str, Any] = field(default_factory=dict)

    def timing_event(self) -> TimingEvent | None:
        if not self.timing_eligible or not self.selected_perfection_route or not self.perfection_candidate:
            return None
        candidate = self.perfection_candidate
        raw = (self.timing_context or {}).get("raw_timing_evidence") or {}
        actor = candidate.get("actor") or candidate.get("source_planet") or raw.get("querent") or raw.get("source_significator") or raw.get("primary_a")
        target = candidate.get("target") or candidate.get("target_planet") or raw.get("quesited") or raw.get("target_significator") or raw.get("primary_b")
        return TimingEvent(
            event_id=self.event_id,
            timing_event_id=f"TIMING:{self.event_id}:{self.selected_perfection_route}",
            source_event_id=self.event_id,
            proposition_family=self.proposition_family,
            event_type=self.event_type,
            perfection_route=self.selected_perfection_route,
            actor=actor,
            target=target,
            actor_house=candidate.get("actor_house"),
            target_house=candidate.get("target_house"),
            aspect=candidate.get("aspect") or raw.get("aspect") or raw.get("source_aspect") or raw.get("primary_a_aspect"),
            degrees_to_perfection=(candidate.get("degrees_to_perfection")
                                   if candidate.get("degrees_to_perfection") is not None
                                   else raw.get("raw_arc_distance_deg")),
            astronomical_exact_datetime=self.astronomical_exact_datetime,
            timing_context={
                "distance_source": self.timing_distance_source,
                "route_id": self.timing_context.get("route_id") or self.selected_perfection_route,
                **self.timing_context,
            },
            doctrine_id=self.doctrine_id,
            rule_ids=self.rule_ids,
            source_provenance=self.source_provenance,
        )


def timing_admission(event: HoraryEvent) -> tuple[bool, str]:
    """Apply the universal fail-closed timing gate."""
    if not event.timing_allowed:
        return False, "PROPOSITION_TIMING_NOT_ALLOWED"
    if event.judgment_status not in CERTIFIED_EVENT_STATUSES:
        return False, "EVENT_NOT_CERTIFIED"
    if event.perfection_status not in {"CERTIFIED", "DIRECT_PERFECTION_VERIFIED", "EVENT_PERFECTS"}:
        return False, "PERFECTION_NOT_CERTIFIED"
    if not event.selected_perfection_route or not event.timing_distance_source:
        return False, "TIMING_DISTANCE_SOURCE_MISSING"
    if set(event.blockers) & TERMINAL_BLOCKERS:
        return False, "TERMINAL_BLOCKER"
    return True, "CERTIFIED_EVENT_ROUTE"


__all__ = ["HoraryEvent", "TimingEvent", "timing_admission", "normalize_blockers"]
