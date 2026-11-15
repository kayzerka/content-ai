"""C84 product-level WAR_START threshold.

This module classifies already-computed canonical Engine evidence.  It does
not calculate aspects, houses, receptions, timing, or new astrology.
"""
from __future__ import annotations

from typing import Any
from hashlib import sha256


def classify_negotiation_state(
    *,
    negotiation_context: str = "UNKNOWN",
    armed_event: bool | None = None,
    armed_event_evidence_complete: bool = False,
    scope_match: bool = True,
    applicable: bool = True,
) -> dict[str, Any]:
    """C102 negotiation truth table over scoped semantic evidence."""
    if not applicable:
        return {"state": "NOT_APPLICABLE", "reason": "NO_APPLICABLE_ROUTE", "producer": "C102"}
    if not scope_match:
        return {"state": "UNKNOWN", "reason": "CONTEXT_SCOPE_MISMATCH", "producer": "C102"}
    armed_certified = armed_event is True and armed_event_evidence_complete
    if negotiation_context == "NEGOTIATION_PRESENT":
        if armed_certified:
            return {"state": "NOT_NEGOTIATION_ONLY", "reason": "MIXED_ARMED_AND_NEGOTIATION", "producer": "C102"}
        if armed_event is False and armed_event_evidence_complete:
            return {"state": "NEGOTIATION_ONLY", "reason": "NEGOTIATION_PRESENT_ONLY", "producer": "C102"}
        return {"state": "UNKNOWN", "reason": "ARMED_CHARACTER_INCOMPLETE", "producer": "C102"}
    if negotiation_context == "NEGOTIATION_ABSENT":
        return {"state": "NOT_NEGOTIATION_ONLY", "reason": "AUTHORITATIVE_NEGOTIATION_ABSENT", "producer": "C102"}
    if armed_certified:
        return {"state": "NOT_NEGOTIATION_ONLY", "reason": "CERTIFIED_ARMED_EVENT", "producer": "C102"}
    return {"state": "UNKNOWN", "reason": "NO_NEGOTIATION_EXCLUSION", "producer": "C102"}


def _stage_id(record: dict[str, Any]) -> str:
    """Stable identity for a proposition-level route event.

    This is deliberately derived only from certified route identity fields;
    it does not recalculate astronomy or use list/database order.
    """
    key = "|".join(str(record.get(name) or "") for name in (
        "proposition", "route_family", "principal_actor_a", "principal_actor_b",
        "mediator", "collector", "aspect", "exactness_datetime", "source_candidate_id",
    ))
    return "EVENT_STAGE:" + sha256(key.encode("utf-8")).hexdigest()[:20]


def enumerate_certified_proposition_events(
    *,
    proposition_type: str,
    direct_evidence: dict[str, Any] | None,
    translation_evidence: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    collection_evidence: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    search_complete: bool,
    search_horizon: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Enumerate certified route events without changing singular judgment.

    Existing route calculators remain authoritative.  This function only
    retains their already-certified outputs for event topology; failed or
    unevaluated candidates are not promoted to event stages.
    """
    if proposition_type != "WAR_START":
        return {"records": [], "search_complete": bool(search_complete), "search_horizon": search_horizon or {}}
    candidates: list[dict[str, Any]] = []
    direct = direct_evidence or {}
    direct_status = direct.get("status")
    direct_admitted = direct.get("direct_perfection_verified") is True
    direct_blocked = direct_status in {"PROHIBITION_VERIFIED", "FRUSTRATION_VERIFIED", "REFRANATION"}
    if direct_admitted or direct_blocked:
        candidates.append({
            "proposition": proposition_type,
            "route_family": "DIRECT",
            "principal_actor_a": direct.get("principal_actor_a") or direct.get("source_planet"),
            "principal_actor_b": direct.get("principal_actor_b") or direct.get("target_planet"),
            "mediator": None,
            "collector": None,
            "aspect": direct.get("aspect") or direct.get("aspect_type"),
            "applying_state": direct.get("applying_state") or direct.get("motion_state"),
            "exactness_datetime": direct.get("future_exactness_datetime") or direct.get("exactness_datetime"),
            "future_exactness": direct.get("future_exactness_verified") or direct.get("future_exactness_exists"),
            "perfects": bool(direct_admitted),
            "terminal_state": direct_status or "DIRECT_PERFECTION_VERIFIED",
            "route_truth": "TRUE" if direct_admitted else "UNKNOWN",
            "admitted": bool(direct_admitted),
            "blocked": bool(direct_blocked),
            "prohibited": direct_status == "PROHIBITION_VERIFIED",
            "refranated": direct_status == "REFRANATION",
            "frustrated": direct_status == "FRUSTRATION_VERIFIED",
            "sign_change_state": direct.get("exactness_before_sign_change"),
            "station_state": direct.get("exactness_before_station"),
            "refranation_state": direct.get("refranation_clear"),
            "source_candidate_id": direct.get("route_id") or "DIRECT_PERFECTION",
            "linked_to": direct.get("linked_to"),
            "route_dependency": direct.get("route_dependency"),
            "event_scope": "WAR_START",
            "proposition_scope": proposition_type,
            "source_authority": "FROZEN_ENGINE_ROUTE_OUTPUT",
        })
    for item in (*translation_evidence, *collection_evidence):
        if not isinstance(item, dict) or item.get("status") not in {"TRANSLATION_VERIFIED", "COLLECTION_VERIFIED"}:
            continue
        route = "TRANSLATION" if item["status"] == "TRANSLATION_VERIFIED" else "COLLECTION"
        candidates.append({
            "proposition": proposition_type,
            "route_family": route,
            "principal_actor_a": item.get("primary_a") or item.get("source_planet"),
            "principal_actor_b": item.get("primary_b") or item.get("target_planet"),
            "mediator": item.get("translator") if route == "TRANSLATION" else item.get("collector"),
            "collector": item.get("collector") if route == "COLLECTION" else None,
            "aspect": item.get("aspect") or item.get("aspect_type"),
            "applying_state": item.get("motion_state") or item.get("applying_state"),
            "exactness_datetime": item.get("exactness_datetime") or item.get("future_exactness_datetime"),
            "future_exactness": item.get("dynamic_ephemeris_verified"),
            "perfects": True,
            "terminal_state": item.get("status"),
            "route_truth": "TRUE",
            "admitted": True,
            "blocked": False,
            "prohibited": False,
            "refranated": item.get("refranation_clear") is False,
            "frustrated": False,
            "sign_change_state": item.get("exactness_before_sign_change"),
            "station_state": item.get("exactness_before_station"),
            "refranation_state": item.get("refranation_clear"),
            "source_candidate_id": item.get("route_id") or item.get("candidate_id") or item["status"],
            "linked_to": item.get("linked_to"),
            "route_dependency": item.get("route_dependency"),
            "event_scope": "WAR_START",
            "proposition_scope": proposition_type,
            "source_authority": "FROZEN_ENGINE_ROUTE_OUTPUT",
        })
    # Deduplicate records describing the same route event while retaining all
    # source candidate IDs for provenance.
    dedup: dict[str, dict[str, Any]] = {}
    for record in candidates:
        identity = "|".join(str(record.get(name) or "") for name in (
            "proposition", "route_family", "principal_actor_a", "principal_actor_b",
            "mediator", "collector", "aspect", "exactness_datetime",
        ))
        existing = dedup.get(identity)
        if existing is None:
            record = dict(record)
            record["source_candidate_ids"] = [record.pop("source_candidate_id")]
            record["event_stage_id"] = _stage_id({**record, "source_candidate_id": record["source_candidate_ids"][0]})
            dedup[identity] = record
        else:
            existing["source_candidate_ids"].append(record.get("source_candidate_id"))
    records = list(dedup.values())
    # Ordering is available only from certified exactness/time fields.  Keep
    # unknown order explicit; never use enumeration order as astronomy.
    records.sort(key=lambda item: (str(item.get("exactness_datetime") or "~"), item["event_stage_id"]))
    for index, record in enumerate(records):
        record["temporal_order"] = index + 1 if record.get("exactness_datetime") else None
    return {"records": records, "search_complete": bool(search_complete), "search_horizon": search_horizon or {}}


def build_c101_event_topology(
    *,
    proposition_type: str,
    direct_evidence: dict[str, Any] | None,
    translation_evidence: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    collection_evidence: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    search_complete: bool,
) -> dict[str, Any]:
    """Build a lossless event ledger from certified route outputs.

    This records topology only; it does not reinterpret route mechanics or
    infer event character from a single aspect/contact.
    """
    if proposition_type != "WAR_START":
        return {"topology": "NOT_APPLICABLE", "search_complete": search_complete, "ledger": []}
    enumeration = enumerate_certified_proposition_events(
        proposition_type=proposition_type,
        direct_evidence=direct_evidence,
        translation_evidence=translation_evidence,
        collection_evidence=collection_evidence,
        search_complete=search_complete,
    )
    records = enumeration["records"]
    ledger = [{**record, "event_id": record["event_stage_id"], "route_type": record["route_family"],
               "applying_or_separating": record.get("applying_state"),
               "future_exactness": record.get("future_exactness"),
               "terminal_status": record.get("terminal_state")} for record in records if record.get("admitted")]
    if not search_complete:
        topology = "UNKNOWN"
    elif len(ledger) == 0:
        topology = "NO_EVENT"
    elif len(ledger) == 1 and ledger[0]["route_type"] == "DIRECT":
        topology = "SINGLE_BOUNDED_EVENT"
    elif len(ledger) == 1:
        topology = "MEDIATED_SINGLE_PERFECTION"
    elif all(item.get("route_type") in {"TRANSLATION", "COLLECTION"} for item in ledger):
        topology = "MEDIATED_SINGLE_PERFECTION"
    else:
        # Multiple records are not enough to prove a linked event chain.  The
        # engine currently has no certified linkage relation for independent
        # secondary stages, so fail closed until such records are supplied.
        linked = all(item.get("linked_to") for item in ledger)
        topology = "MULTI_STAGE_LINKED_EVENT" if linked else "UNKNOWN"
    return {"topology": topology, "search_complete": search_complete, "ledger": ledger,
            "event_records": records, "search_horizon": enumeration["search_horizon"]}


def derive_c99_positive_event_evidence(
    snapshot: dict[str, Any],
    *,
    direct_verified: bool,
    direct_evidence: dict[str, Any] | None,
    route_context: dict[str, Any] | None,
) -> dict[str, Any]:
    """Derive C99 semantic evidence from already-certified Engine evidence.

    This function never calculates astrology. Commencement is derived only
    from certified route-temporal evidence. Negotiation and isolated-contact
    states require independent certified semantic signals; route admission or
    armed contact cannot manufacture either exclusion.
    """
    result = {
        "commencement_evidence": "UNKNOWN",
        "negotiation_only": "UNKNOWN",
        "isolated_contact_only": "UNKNOWN",
        "producer_status": "C99_EVIDENCE_INSUFFICIENT",
        "producer_evidence": {},
    }
    if snapshot.get("proposition_type") != "WAR_START":
        result.update({
            "commencement_evidence": "NOT_APPLICABLE",
            "negotiation_only": "NOT_APPLICABLE",
            "isolated_contact_only": "NOT_APPLICABLE",
            "producer_status": "NOT_APPLICABLE_WRONG_PROPOSITION",
        })
        return result
    if not direct_verified:
        result.update({
            "commencement_evidence": "NOT_APPLICABLE",
            "negotiation_only": "NOT_APPLICABLE",
            "isolated_contact_only": "NOT_APPLICABLE",
            "producer_status": "NOT_APPLICABLE_NO_ADMITTED_DIRECT_ROUTE",
        })
        return result
    context = dict(route_context or {})
    diagnostic = snapshot.get("armed_contact_diagnostic") or {}
    future_route = (
        context.get("motion_state") == "APPLYING"
        and context.get("future_exactness_exists") is True
        and context.get("exactness_before_sign_change") is not False
        and context.get("exactness_before_station") is not False
        and context.get("refranation_clear") is not False
    )
    conclusively_nonprospective = (
        context.get("motion_state") in {"SEPARATING", "SEPARATING_CONTACT"}
        or context.get("future_exactness_exists") is False
        or context.get("exactness_before_sign_change") is False
        or context.get("exactness_before_station") is False
        or context.get("refranation_clear") is False
    )
    if future_route:
        result["commencement_evidence"] = True
    elif conclusively_nonprospective:
        result["commencement_evidence"] = False
    result["producer_evidence"] = {
        "armed_contact": diagnostic.get("occurrence_status"),
        "future_route": future_route,
        "direct_route": direct_evidence or {},
    }
    semantic = snapshot.get("certified_event_semantics") or {}
    negotiation_state = semantic.get("negotiation_state")
    isolated_state = semantic.get("isolated_contact_state")
    if negotiation_state in {"NEGOTIATION_ONLY", "NOT_NEGOTIATION_ONLY"}:
        result["negotiation_only"] = negotiation_state == "NEGOTIATION_ONLY"
    if isolated_state in {"ISOLATED_CONTACT_ONLY", "NOT_ISOLATED_CONTACT_ONLY"}:
        result["isolated_contact_only"] = isolated_state == "ISOLATED_CONTACT_ONLY"
    result["producer_status"] = (
        "C99_COMMENCEMENT_RESOLVED_SEMANTIC_STATES_UNKNOWN"
        if result["commencement_evidence"] is True
        else "C99_CERTIFIED_SEMANTIC_INPUTS_INSUFFICIENT"
    )
    return result


def evaluate_war_start_threshold(
    snapshot: dict[str, Any],
    *,
    direct_verified: bool,
    selected_route: str | None,
    direct_evidence: dict[str, Any] | None,
    resolution_status: str,
    blockers: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    route_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply PRODUCT_WAR_START_THRESHOLD_V1 to immutable evidence.

    Existing-conflict and commencement flags are intentionally explicit.  A
    missing flag is UNKNOWN and therefore cannot produce YES.
    """
    roles = tuple(snapshot.get("role_bindings") or ())
    # Role bindings carry house ownership; the canonical significator/ruler is
    # resolved by the event/perfection contract downstream.  Requiring a
    # duplicated `ruler` field here would falsely report resolved principals as
    # missing and is precisely the transport loss C85 is meant to detect.
    principals = [
        r for r in roles
        if r.get("radical_house") is not None
        and r.get("role") in {"COUNTRY_STATE", "OPPOSING_SIDE", "SUBJECT_COUNTRY", "OPEN_OPPOSING_PARTY"}
    ]
    existing_state = snapshot.get("existing_conflict_state", "UNKNOWN")
    commencement = snapshot.get("commencement_evidence", "UNKNOWN")
    armed = snapshot.get("armed_character_evidence", "UNKNOWN")
    negotiation = snapshot.get("negotiation_only", "UNKNOWN")
    isolated = snapshot.get("isolated_contact_only", "UNKNOWN")
    continuation = snapshot.get("continuation_of_existing_war", "UNKNOWN")
    terminal = [
        b for b in blockers
        if (isinstance(b, dict) and b.get("terminal"))
        or (isinstance(b, str) and b in {
            "PROHIBITION", "FRUSTRATION", "REFRANATION", "FAILED_TRANSLATION",
            "FAILED_COLLECTION", "STATION_BEFORE_PERFECTION", "SIGN_CHANGE_BEFORE_PERFECTION",
        })
    ]

    event_id = snapshot.get("event_id") or snapshot.get("canonical_event_id")
    role_ids = [str(r.get("role")) for r in roles if r.get("role")]
    route_context = dict(route_context or {})
    route_status = str((direct_evidence or {}).get("status") or resolution_status)
    route_verified = bool(direct_verified and selected_route == "DIRECT_PERFECTION")
    # A dynamically verified interference verdict proves that a direct
    # candidate existed and was reached before a terminal event.  The engine
    # deliberately sets direct_perfection_verified=False in that case, so do
    # not confuse “blocked candidate” with “no candidate”.
    blocked_candidate_status = route_status in {
        "PROHIBITION_VERIFIED", "FRUSTRATION_VERIFIED", "AMBIGUOUS_INTERFERENCE_VERIFIED",
    }
    route_candidate_valid = bool(
        route_verified
        or (
            blocked_candidate_status
            and len(principals) >= 2
            and (
                route_context.get("within_current_orb") is True
                or (direct_evidence or {}).get("primary_dynamic_event") is not None
            )
            and (
                route_context.get("future_exactness_exists") is not False
                or (direct_evidence or {}).get("primary_dynamic_event") is not None
            )
        )
    )
    route_between = route_candidate_valid and len(principals) >= 2
    separation_only = bool(
        (direct_evidence or {}).get("applying_state") in {"SEPARATING", "SEPARATING_CONTACT"}
        or "separating" in str((direct_evidence or {}).get("evidence", "")).lower()
    )
    # A deterministic, lossless contract for every PM_H1/H2/H3 input.  The
    # classification is epistemic: it reports why a value is missing and
    # never manufactures testimony.
    atomic = []
    route_admitted = bool(route_verified and not terminal)

    def _terminal_negative_translation(item: Any) -> bool:
        if not isinstance(item, dict):
            return False
        if item.get("status") == "TRANSLATION_VERIFIED":
            return False
        if item.get("status") in {"NOT_EVALUABLE", "TARGET_OWNERSHIP_UNRESOLVED"}:
            return False
        if item.get("upstream_status") in {"NOT_EVALUABLE", "TARGET_OWNERSHIP_UNRESOLVED"}:
            return False
        source_orb = item.get("source_orb")
        target_orb = item.get("target_orb")
        # A terminal outside-orb/invalid sequence is negative only when both
        # endpoint diagnostics exist and no ownership/raw-data uncertainty is
        # present. This is the C94 route contract, not event negation.
        return (
            item.get("status") in {"INVALID_DYNAMIC_TRANSLATION_SEQUENCE", "TRANSLATION_NOT_VERIFIED"}
            and item.get("upstream_status") in {"SOURCE_OUTSIDE_ORB", "TARGET_OUTSIDE_ORB", "TRANSLATION_NOT_VERIFIED"}
            and isinstance(source_orb, dict)
            and isinstance(target_orb, dict)
        )

    def _translation_truth() -> tuple[str, dict[str, Any]]:
        candidates = list(snapshot.get("translation_evidence") or ())
        if not candidates:
            return "UNKNOWN", {"search_space_exhausted": False, "candidates": 0}
        if any(item.get("status") == "TRANSLATION_VERIFIED" for item in candidates if isinstance(item, dict)):
            return "TRUE", {"search_space_exhausted": True, "candidates": len(candidates)}
        if all(_terminal_negative_translation(item) for item in candidates):
            return "FALSE", {"search_space_exhausted": True, "candidates": len(candidates), "unknown_terminals": 0, "unevaluated": 0}
        return "UNKNOWN", {"search_space_exhausted": True, "candidates": len(candidates), "unknown_terminals": 1}

    def _terminal_negative_collection(item: Any) -> bool:
        if not isinstance(item, dict) or item.get("status") == "COLLECTION_VERIFIED":
            return False
        if item.get("status") in {"NOT_EVALUABLE", "COLLECTION_OWNERSHIP_UNRESOLVED"}:
            return False
        required = ("dynamic_contacts_verified", "motion_gate_passed", "refranation_clear", "reception_gate_passed", "strength_gate_passed")
        return all(key in item and isinstance(item.get(key), bool) for key in required) and item.get("collection_verified") is False

    def _collection_truth() -> tuple[str, dict[str, Any]]:
        candidates = list(snapshot.get("collection_evidence") or ())
        if not candidates:
            return "UNKNOWN", {"search_space_exhausted": False, "candidates": 0}
        if any(item.get("status") == "COLLECTION_VERIFIED" for item in candidates if isinstance(item, dict)):
            return "TRUE", {"search_space_exhausted": True, "candidates": len(candidates)}
        if all(_terminal_negative_collection(item) for item in candidates):
            return "FALSE", {"search_space_exhausted": True, "candidates": len(candidates), "unknown_terminals": 0, "unevaluated": 0}
        return "UNKNOWN", {"search_space_exhausted": True, "candidates": len(candidates), "unknown_terminals": 1}

    if route_verified or blocked_candidate_status:
        direct_truth = "TRUE"
    elif route_status == "NO_PRIMARY_PERFECTION" and route_context.get("motion_state") in {"SEPARATING", "SEPARATING_CONTACT"}:
        direct_truth = "FALSE"
    elif route_status in {"NOT_EVALUABLE", "OWNERSHIP_UNRESOLVED"}:
        direct_truth = "UNKNOWN"
    else:
        direct_truth = "UNKNOWN"
    translation_truth, translation_audit = _translation_truth()
    collection_truth, collection_audit = _collection_truth()
    all_certified_routes_false = (
        direct_truth == "FALSE"
        and translation_truth == "FALSE"
        and collection_truth == "FALSE"
    )
    route_subconditions = {
        "canonical_principals_valid": len(principals) >= 2,
        "major_aspect_relation": route_context.get("aspect"),
        "current_separation_deg": route_context.get("current_separation_deg"),
        "deviation_from_exactness_deg": route_context.get("deviation_from_exactness_deg"),
        "applying": route_context.get("motion_state") == "APPLYING",
        "within_current_orb": route_context.get("within_current_orb"),
        "effective_orb_deg": route_context.get("effective_orb_deg"),
        "future_exactness_exists": route_context.get("future_exactness_exists"),
        "future_exactness_datetime": route_context.get("future_exactness_datetime"),
        "future_exactness_days": route_context.get("future_exactness_days"),
        "constant_speed_projection_days": route_context.get("constant_speed_projection_days"),
        "exactness_before_sign_change": route_context.get("exactness_before_sign_change"),
        "exactness_before_station": route_context.get("exactness_before_station"),
        "refranation_clear": route_context.get("refranation_clear"),
        "terminal_blocker": terminal,
        "route_candidate_valid_before_blocker": route_candidate_valid,
        "route_admitted": route_admitted,
        "decisive_failure": (
            "CURRENT_ORB_GATE" if route_context.get("within_current_orb") is False
            else "NO_VERIFIED_DIRECT_ROUTE" if not route_verified else None
        ),
    }

    def add(rule_id, name, status, required, actual, source_field, component,
            evidence=None, failure_reason=None, root_cause_class=None):
        atomic.append({
            "rule_id": rule_id, "rule_name": name, "status": status,
            "required_value": required, "actual_value": actual,
            "source_field": source_field, "source_component": component,
            "event_id": event_id, "role_ids": role_ids,
            "evidence": evidence if evidence is not None else {},
            "failure_reason": failure_reason,
            "root_cause_class": root_cause_class,
        })

    add("PM_H1.1", "TWO_CANONICAL_STATE_PRINCIPALS", "PASS",
        "two resolved proposition-owned principals", len(principals),
        "role_bindings", "canonical_event", {"principals": principals}) if len(principals) >= 2 else add(
        "PM_H1.1", "TWO_CANONICAL_STATE_PRINCIPALS", "FAIL",
        "two resolved proposition-owned principals", len(principals),
        "role_bindings", "canonical_event", {"principals": principals},
        "state principals are not both resolved", "B")
    add("PM_H1.2", "WAR_START_PROPOSITION_IDENTITY", "PASS" if snapshot.get("proposition_type") == "WAR_START" else "FAIL",
        "WAR_START", snapshot.get("proposition_type"), "proposition_type", "semantic_classifier",
        {}, None if snapshot.get("proposition_type") == "WAR_START" else "wrong proposition identity", "E" if snapshot.get("proposition_type") != "WAR_START" else None)
    add("PM_H1.3", "VALID_FUTURE_EVENT_ROUTE", "PASS" if route_candidate_valid else "FAIL",
        "verified direct WAR_START route", selected_route or route_status, "direct_evidence", "perfection_engine",
        direct_evidence or {}, None if route_candidate_valid else "no certified direct route", "A" if not route_candidate_valid else None)
    add("PM_H1.4", "ROUTE_BETWEEN_PROPOSITION_OWNED_PRINCIPALS", "PASS" if route_between else "UNRESOLVED",
        "route principals equal canonical state principals", route_between, "event_perfection_pair", "canonical_event",
        {"principal_count": len(principals)}, None if route_between else "no admitted route to compare", "K")
    add("PM_H1.5", "ARMED_OR_HOSTILE_CHARACTER", "PASS" if armed is True else ("FAIL" if armed is False else "UNRESOLVED"),
        True, armed, "armed_character_evidence", "armed_contact_diagnostic", {},
        None if armed is True else "armed character evidence is unavailable or not certified", "K" if armed in ("UNKNOWN", "UNRESOLVED") else "A")
    add("PM_H1.6", "COMMENCEMENT_COMPATIBILITY", "PASS" if commencement is True else ("FAIL" if commencement is False else "UNRESOLVED"),
        True, commencement, "commencement_evidence", "war_start_threshold", {},
        None if commencement is True else "commencement-specific evidence is unavailable", "K" if commencement in ("UNKNOWN", "UNRESOLVED") else "A")
    add("PM_H1.7", "NO_TERMINAL_BLOCKER", "PASS" if not terminal else "FAIL",
        False, terminal, "blockers", "perfection_engine", {"blockers": terminal},
        None if not terminal else "terminal blocker defeats admitted route", "I" if terminal else None)
    add("PM_H1.8", "NOT_NEGOTIATION_ONLY", "PASS" if negotiation is False else ("FAIL" if negotiation is True else "UNRESOLVED"),
        False, negotiation, "negotiation_only", "war_start_threshold", {},
        None if negotiation is False else "negotiation exclusion is unavailable", "K" if negotiation in ("UNKNOWN", "UNRESOLVED") else "A")
    add("PM_H1.9", "NOT_HISTORICAL_OR_SEPARATING_ONLY", "PASS" if not separation_only else "FAIL",
        False, separation_only, "direct_evidence", "perfection_engine", {"route_status": route_status},
        None if not separation_only else "route evidence is absent, outside orb, or separating", "A" if separation_only else None)
    add("PM_H1.10", "PM_H2_AND_PM_H3_SATISFIED", "PASS" if existing_state == "NO_KNOWN_EXISTING_CONFLICT" and isolated is False and continuation is False else "UNRESOLVED",
        True, {"existing_conflict_state": existing_state, "isolated_contact_only": isolated, "continuation": continuation},
        "existing_conflict_state", "war_start_threshold", {}, "PM_H2/PM_H3 state is not fully established", "J" if existing_state in ("UNKNOWN", "UNRESOLVED") else "K")
    add("PM_H2.1", "EXISTING_CONFLICT_STATE_RESOLVED", "PASS" if existing_state in {"NO_KNOWN_EXISTING_CONFLICT", "EXISTING_CONFLICT"} else "UNRESOLVED",
        "explicit conflict state", existing_state, "existing_conflict_state", "product_state", {},
        None if existing_state in {"NO_KNOWN_EXISTING_CONFLICT", "EXISTING_CONFLICT"} else "required state unavailable", "J")
    add("PM_H2.2", "UNKNOWN_STATE_CANNOT_BECOME_NEW_WAR", "PASS",
        "unknown does not imply new war", "fail-closed", "existing_conflict_state", "C84_safety_policy", {}, None, None)
    add("PM_H3.1", "CONTACT_NOT_WAR_START", "PASS", "contact evidence is not terminal WAR_START", "evidence_only",
        "armed_contact_diagnostic", "PM_H3", {}, None, None)
    add("PM_H3.2", "ISOLATED_CONTACT_EXCLUSION", "PASS" if isolated is False else ("FAIL" if isolated is True else "UNRESOLVED"),
        False, isolated, "isolated_contact_only", "war_start_threshold", {},
        None if isolated is False else "isolated-contact exclusion unavailable", "K" if isolated in ("UNKNOWN", "UNRESOLVED") else "A")
    add("PM_H3.3", "BATTLE_NOT_WAR_START", "PASS", "battle/contact cannot independently satisfy threshold", "enforced",
        "armed_contact_diagnostic", "PM_H3", {}, None, None)

    support = []
    if principals:
        support.append("TWO_CANONICAL_STATE_PRINCIPALS")
    if route_verified:
        support.append("DIRECT_ROUTE_VERIFIED")
    if armed is True:
        support.append("ARMED_CHARACTER_ESTABLISHED")
    missing = []
    for key, value in (
        ("EXISTING_CONFLICT_STATE", existing_state),
        ("COMMENCEMENT_EVIDENCE", commencement),
        ("ARMED_CHARACTER_EVIDENCE", armed),
        ("NEGOTIATION_EXCLUSION", negotiation),
        ("ISOLATED_CONTACT_EXCLUSION", isolated),
        ("CONTINUATION_EXCLUSION", continuation),
    ):
        if value in (None, "UNKNOWN", "UNRESOLVED"):
            missing.append(key)

    # C96 producer contract.  These fields are deliberately not fabricated:
    # some are external/contextual and some have no certified chart producer.
    # Their applicability is explicit so a route-exhausted negative result
    # does not present positive-route UNKNOWNs as missing negative evidence.
    positive_route_required = bool(route_candidate_valid or direct_truth == "TRUE"
                                   or translation_truth == "TRUE"
                                   or collection_truth == "TRUE")
    producer_specs = {
        "EXISTING_CONFLICT_STATE": {
            "value": existing_state,
            "producer": "external_product_context",
            "producer_status": "UNAVAILABLE_WITHOUT_APPROVED_CONTEXT",
            "applicability": "REQUIRED_FOR_ADMITTED_ROUTE" if positive_route_required else "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION",
        },
        "COMMENCEMENT_EVIDENCE": {
            "value": commencement,
            "producer": "war_start_event_evidence",
            "producer_status": "NO_CERTIFIED_INDEPENDENT_PRODUCER",
            "applicability": "REQUIRED_FOR_ADMITTED_ROUTE" if positive_route_required else "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION",
        },
        "ARMED_CHARACTER_EVIDENCE": {
            "value": armed,
            "producer": "armed_contact_diagnostic",
            "producer_status": "CALCULATED_WHEN_DIAGNOSTIC_ROUTE_EXISTS" if snapshot.get("armed_contact_diagnostic") else "NO_DIAGNOSTIC_ROUTE",
            "applicability": "REQUIRED_FOR_ADMITTED_ROUTE" if positive_route_required else "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION",
        },
        "NEGOTIATION_EXCLUSION": {
            "value": negotiation,
            "producer": "war_start_nature_discriminator",
            "producer_status": "NO_CERTIFIED_NEGOTIATION_DETECTOR",
            "applicability": "REQUIRED_FOR_ADMITTED_ROUTE" if positive_route_required else "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION",
        },
        "ISOLATED_CONTACT_EXCLUSION": {
            "value": isolated,
            "producer": "war_start_nature_discriminator",
            "producer_status": "NO_CERTIFIED_ISOLATED_CONTACT_DETECTOR",
            "applicability": "REQUIRED_FOR_ADMITTED_ROUTE" if positive_route_required else "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION",
        },
        "CONTINUATION_EXCLUSION": {
            "value": continuation,
            "producer": "existing_conflict_context",
            "producer_status": "DERIVED_CONTEXT_UNAVAILABLE",
            "applicability": "REQUIRED_FOR_ADMITTED_ROUTE" if positive_route_required else "NOT_REQUIRED_AFTER_ROUTE_EXHAUSTION",
        },
    }
    applicable_missing = missing if positive_route_required else []

    if terminal and route_candidate_valid:
        status = "PREVENTED"
        reason = "Сертифікований блокуючий механізм перешкоджає завершенню допущеного прямого маршруту."
    elif (
        snapshot.get("proposition_type") == "WAR_START"
        and all_certified_routes_false
        and not route_candidate_valid
        and not (terminal and route_candidate_valid)
    ):
        # C95: route exhaustion is a proposition-scoped negative result.  The
        # unresolved PM_H2/PM_H3 fields classify an admitted positive route;
        # they cannot resurrect WAR_START after every certified route is
        # definitively false.  This does not assert anything about real-world
        # peace, conflict, or future contact.
        status = "NOT_SHOWN"
        reason = "Усі сертифіковані маршрути початку нової війни вичерпані без підтвердження події."
    elif (
        snapshot.get("proposition_type") == "WAR_START"
        and len(principals) >= 2
        and direct_verified
        and selected_route == "DIRECT_PERFECTION"
        and existing_state == "NO_KNOWN_EXISTING_CONFLICT"
        and commencement is True
        and armed is True
        and negotiation is False
        and isolated is False
        and continuation is False
    ):
        status = "YES"
        reason = "Сертифікований набір свідчень для початку нової війни виконано."
    elif (
        snapshot.get("proposition_type") == "WAR_START"
        and existing_state == "NO_KNOWN_EXISTING_CONFLICT"
        and commencement is False
        and isolated is False
        and continuation is False
        and not direct_verified
        and resolution_status in {"NO_PERFECTION", "NO_VERIFIED_PERFECTION"}
    ):
        status = "NOT_SHOWN"
        reason = "Повний набір доказів не показує чинного позитивного маршруту початку нової війни."
    else:
        status = "CANNOT_DETERMINE"
        decisive = []
        if not route_verified:
            if route_context.get("within_current_orb") is False:
                deviation = route_context.get("deviation_from_exactness_deg")
                effective = route_context.get("effective_orb_deg")
                decisive.append(
                    "відхилення від exactness "
                    f"{float(deviation):.4f}° перевищує сертифікований ефективний orb "
                    f"{float(effective):.4f}°; тому майбутня exactness не допускається як прямий маршрут"
                )
            else:
                decisive.append("між канонічними сигніфікаторами не сформовано підтвердженого майбутнього прямого маршруту перфекції")
        if existing_state in (None, "UNKNOWN", "UNRESOLVED"):
            decisive.append("стан уже наявного прямого конфлікту не визначено")
        if armed in (None, "UNKNOWN", "UNRESOLVED"):
            decisive.append("окреме свідчення збройного характеру події не сертифіковане")
        if commencement in (None, "UNKNOWN", "UNRESOLVED"):
            decisive.append("свідчення саме початку нової війни не встановлено")
        reason = (
            "Карта не дає надійного висновку: " + "; ".join(decisive[:3]) + "."
            if decisive else
            "Карта не дає надійного висновку щодо початку нової війни."
        )

    # Keep the client-facing explanation separate from the forensic reason.
    # The latter intentionally contains engine vocabulary and numeric gates;
    # the former is a deterministic, plain-language rendering of the same
    # evidence and never changes the judgment state.
    if status == "YES":
        human_reason = "Карта підтверджує достатній набір свідчень для запитаної події."
    elif status == "PREVENTED":
        human_reason = "Карта показує формування події, але сертифікований блокуючий механізм перериває її реалізацію."
    elif status == "NOT_SHOWN":
        human_reason = (
            "Карта не показує початку запитаної нової війни: усі сертифіковані "
            "маршрути перевірені й не формують цієї події."
            if all_certified_routes_false
            else "Карта не показує достатнього підтвердження запитаної події."
        )
    else:
        human_parts = []
        motion_state = str(route_context.get("motion_state") or "").upper()
        if motion_state in {"SEPARATING", "SEPARATING_CONTACT"}:
            human_parts.append(
                "Основні сигніфікатори розходяться від найближчого точного аспекту, тому підтвердженого майбутнього прямого маршруту немає"
            )
        elif route_context.get("within_current_orb") is False:
            human_parts.append(
                "Система бачить геометричне зближення сигніфікаторів, але воно не утворює допущеного прямого шляху до події"
            )
            if route_context.get("refranation_clear") is False:
                human_parts.append(
                    "до можливого завершення цього зближення один із сигніфікаторів змінює рух, тому шлях не завершується підтвердженою перфекцією"
                )
        elif not route_verified:
            human_parts.append("підтвердженого маршруту реалізації події не сформовано")
        if existing_state in (None, "UNKNOWN", "UNRESOLVED"):
            human_parts.append("не встановлено, чи не триває відповідний конфлікт уже зараз")
        if armed in (None, "UNKNOWN", "UNRESOLVED"):
            human_parts.append("окремого підтвердження збройного характеру події немає")
        if commencement in (None, "UNKNOWN", "UNRESOLVED"):
            human_parts.append("свідчення саме початку нової події не встановлено")
        if snapshot.get("translation_evidence"):
            human_parts.append("передача світла не підтверджена")
        if snapshot.get("collection_evidence"):
            human_parts.append("збирання світла не підтверджене")
        human_reason = "За цією картою неможливо надійно зробити висновок: " + "; ".join(human_parts[:3]) + "." if human_parts else "За цією картою неможливо надійно зробити висновок."

    normalized_reasons = [
        "PRODUCT_WAR_START_THRESHOLD_V1",
        "COMMENCEMENT_THRESHOLD_SATISFIED" if status == "YES" else "COMMENCEMENT_THRESHOLD_INCOMPLETE",
    ]
    if route_status == "PROHIBITION_VERIFIED":
        normalized_reasons.append("DIRECT_ROUTE_PROHIBITED")
    elif not route_candidate_valid:
        normalized_reasons.append("DIRECT_ROUTE_NOT_FORMED")
    if isinstance(direct_evidence, dict) and direct_evidence.get("status") == "NO_PRIMARY_PERFECTION":
        normalized_reasons.append("DIRECT_ROUTE_NOT_FORMED")
        normalized_reasons.append("NO_PRIMARY_PERFECTION")
    if str(route_context.get("motion_state") or "").upper() in {"SEPARATING", "SEPARATING_CONTACT"}:
        normalized_reasons.append("PRIMARY_SIGNIFICATORS_SEPARATING")
    if status == "NOT_SHOWN" and all_certified_routes_false:
        normalized_reasons.append("ALL_CERTIFIED_WAR_START_ROUTES_FALSE")
    normalized_reasons.extend((
        "TRANSLATION_NOT_VERIFIED",
        "COLLECTION_NOT_VERIFIED",
    ))

    return {
        "status": status,
        "result": status,
        "outcome_status": status,
        "event_state": status,
        "reason_codes": list(dict.fromkeys(normalized_reasons)),
        "deterministic_reason": reason,
        "human_reason": human_reason,
        "reason_summary": reason,
        "supporting_evidence": support,
        "blocking_evidence": [b.get("blocker_type") if isinstance(b, dict) else b for b in terminal],
        "missing_requirements": missing,
        "applicable_missing_requirements": applicable_missing,
        "event_evidence_producers": producer_specs,
        "existing_conflict_state": existing_state,
        "route": selected_route or ("DIRECT_PERFECTION" if route_candidate_valid else None),
        "route_evidence": direct_evidence or {},
        "translation_status": "EVIDENCE_ONLY",
        "translation_failure_reasons": [
            item.get("upstream_status") or item.get("status")
            for item in (snapshot.get("translation_evidence") or ())
            if isinstance(item, dict)
        ],
        "collection_status": "EVIDENCE_ONLY",
        "collection_reason": (
            "CANDIDATES_EXIST_BUT_FILTERED"
            if snapshot.get("collection_evidence") else "NO_CANDIDATES_EXIST"
        ),
        "route_truth": {
            "direct": direct_truth,
            "translation": translation_truth,
            "collection": collection_truth,
            "translation_audit": translation_audit,
            "collection_audit": collection_audit,
            "event_level_negation": (
                "NOT_SHOWN_BY_EXHAUSTED_CERTIFIED_ROUTES"
                if status == "NOT_SHOWN" and all_certified_routes_false
                else "NOT_APPROVED_BY_ROUTE_TRUTH_ALONE"
            ),
            "all_certified_routes_false": all_certified_routes_false,
            "negative_guard_set": [],
        },
        "timing_eligible": False,
        "atomic_trace": atomic,
        "valid_future_event_route": route_subconditions,
        "decisive_requirements": [
            item["rule_id"] for item in atomic
            if item["status"] in {"FAIL", "UNRESOLVED"}
        ][:3],
    }
