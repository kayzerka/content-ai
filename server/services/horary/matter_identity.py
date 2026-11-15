"""Deterministic product matter identity resolution (C147B).

This module consumes already-certified semantic fields.  It deliberately does
not compare question prose, chart positions, elapsed time, or outcomes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from typing import Any, Literal

from horary_engine.case_database import (
    CaseDatabase, CircumstanceChangeState, MatterAuthorityStatus,
    QuestionIdentityState,
)

IdentityChoice = Literal[
    "SAME_UNCHANGED_MATTER", "CHANGED_CIRCUMSTANCES", "DIFFERENT_EXAM", "NOT_SURE"
]


@dataclass(frozen=True)
class MatterIdentityDecision:
    state: str
    circumstance_change_state: str
    authority_status: str
    matter_id: str | None
    prior_authoritative_case_id: str | None
    target_context: dict[str, Any]
    clarification_required: bool
    provenance: tuple[str, ...]
    unresolved_fields: tuple[str, ...] = ()
    candidate_matter_ids: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _context(value: dict[str, Any] | None, proposition: str) -> dict[str, Any]:
    """Accept only the versioned structured target context contract."""
    if value is None:
        return {"schema_version": "HORARY_TARGET_CONTEXT_V1", "proposition": proposition}
    if not isinstance(value, dict):
        raise ValueError("matter_target_context must be a structured object")
    result = dict(value)
    result.setdefault("schema_version", "HORARY_TARGET_CONTEXT_V1")
    if result["schema_version"] != "HORARY_TARGET_CONTEXT_V1":
        raise ValueError("unsupported target context schema")
    result.setdefault("proposition", proposition)
    if result.get("proposition") != proposition:
        raise ValueError("target context proposition mismatch")
    # Do not allow prose blobs to become identity evidence.
    for key in result:
        if not isinstance(key, str):
            raise ValueError("target context keys must be strings")
    return result


def _matter_context(matter) -> dict[str, Any]:
    try:
        value = json.loads(matter.target_context_json)
    except (TypeError, ValueError) as exc:
        raise ValueError("stored target context is invalid") from exc
    return value if isinstance(value, dict) else {}


def resolve_exam_pass_identity(
    database: CaseDatabase,
    *,
    case_id: str,
    client_id: str,
    target_context: dict[str, Any] | None,
    identity_choice: IdentityChoice | None = None,
) -> MatterIdentityDecision:
    """Resolve EXAM_PASS identity from explicit typed evidence only."""
    proposition = "EXAM_PASS"
    target = _context(target_context, proposition)
    candidates = database.list_matters(client_id=client_id, canonical_proposition=proposition)
    candidate_ids = tuple(item.matter_id for item in candidates)

    def pending(reason: str, fields: tuple[str, ...] = ("exam_instance_id",)):
        matter, link = database.create_pending_identity_case(
            case_id=case_id, client_id=client_id, canonical_proposition=proposition,
            target_context=target,
        )
        return MatterIdentityDecision(
            QuestionIdentityState.CANNOT_DETERMINE.value,
            CircumstanceChangeState.UNKNOWN.value,
            MatterAuthorityStatus.PENDING_IDENTITY.value,
            matter.matter_id, None, target, True,
            ("C147B", reason), fields, candidate_ids,
        )

    # No prior proposition matter is a certified first matter.  This does not
    # rely on wording or time and does not require an exam ID.
    if not candidates:
        matter, _ = database.create_new_matter_case(
            case_id=case_id, client_id=client_id, canonical_proposition=proposition,
            target_context=target,
        )
        return MatterIdentityDecision(
            QuestionIdentityState.NEW_MATTER.value,
            CircumstanceChangeState.UNKNOWN.value,
            MatterAuthorityStatus.AUTHORITATIVE.value,
            matter.matter_id, None, target, False,
            ("C147B", "NO_PRIOR_CERTIFIED_PROPOSITION_MATTER"), (), (),
        )

    # A typed choice is accepted as product evidence, never reinterpreted by AI.
    prior = None
    if target.get("exam_instance_id") is not None:
        matching = [m for m in candidates if _matter_context(m).get("exam_instance_id") == target["exam_instance_id"]]
        if len(matching) == 1:
            prior = matching[0]
        elif len(matching) > 1:
            # An explicit product choice can disambiguate a matter lineage;
            # use the most recent certified predecessor only for linkage, not
            # to select a favorable judgment.
            if identity_choice in {"SAME_UNCHANGED_MATTER", "CHANGED_CIRCUMSTANCES"}:
                prior = matching[-1]
            else:
                return pending("MULTIPLE_TYPED_PRIOR_MATTERS")
    elif len(candidates) == 1:
        prior = candidates[0]

    if identity_choice == "DIFFERENT_EXAM":
        matter, _ = database.create_new_matter_case(
            case_id=case_id, client_id=client_id, canonical_proposition=proposition,
            target_context=target,
        )
        return MatterIdentityDecision(
            QuestionIdentityState.NEW_MATTER.value, CircumstanceChangeState.UNKNOWN.value,
            MatterAuthorityStatus.AUTHORITATIVE.value, matter.matter_id, None, target, False,
            ("C147B", "EXPLICIT_DIFFERENT_EXAM"), (), candidate_ids,
        )
    if prior is None:
        return pending("PRIOR_MATTER_REQUIRES_TYPED_TARGET_OR_CHOICE")
    prior_link = database.get_authoritative_case(prior.matter_id)
    if prior_link is None:
        return pending("PRIOR_MATTER_HAS_NO_AUTHORITATIVE_CASE", ("prior_authoritative_case",))

    if identity_choice == "SAME_UNCHANGED_MATTER":
        link = database.create_repeated_same_matter_case(
            case_id=case_id, matter_id=prior.matter_id,
            prior_authoritative_case_id=prior_link.case_id,
        )
        return MatterIdentityDecision(
            QuestionIdentityState.REPEATED_SAME_MATTER.value, CircumstanceChangeState.NO.value,
            MatterAuthorityStatus.NON_AUTHORITATIVE_REPEAT.value, prior.matter_id,
            prior_link.case_id, target, False, ("C147B", "EXPLICIT_SAME_UNCHANGED_MATTER"), (), candidate_ids,
        )
    if identity_choice == "CHANGED_CIRCUMSTANCES":
        matter, _ = database.create_changed_circumstances_case(
            case_id=case_id, client_id=client_id, canonical_proposition=proposition,
            target_context=target, prior_authoritative_case_id=prior_link.case_id,
        )
        return MatterIdentityDecision(
            QuestionIdentityState.CHANGED_CIRCUMSTANCES.value, CircumstanceChangeState.YES.value,
            MatterAuthorityStatus.AUTHORITATIVE.value, matter.matter_id,
            prior_link.case_id, target, False, ("C147B", "EXPLICIT_CHANGED_CIRCUMSTANCES"), (), candidate_ids,
        )
    if identity_choice == "NOT_SURE":
        return pending("EXPLICIT_IDENTITY_NOT_SURE")

    # Matching a typed target is only a candidate.  Without explicit evidence
    # that circumstances are unchanged, fail closed instead of guessing.
    return pending("CIRCUMSTANCE_CHANGE_NOT_CERTIFIED", ("circumstance_change_state",))
