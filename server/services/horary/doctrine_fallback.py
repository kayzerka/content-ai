"""C59 proposal and explicit certification boundary.

Fallback is a development/review artifact.  It never mutates the C58 registry
and never produces Engine-eligible bindings by itself.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .doctrine_registry import DoctrineResolution, resolve_doctrine
from .doctrine_sources import DoctrineEvidence, find_doctrine_evidence, validate_source_evidence
from .subject_entity_v21 import SubjectEntityV21


@dataclass(frozen=True)
class DoctrineProposal:
    proposal_id: str
    semantic_key: str
    subject: str
    structure: str
    intent: str
    required_roles: tuple[str, ...]
    candidate_house_bindings: tuple[dict[str, Any], ...]
    derivation_type: str
    perspective_required: bool
    source_evidence: tuple[DoctrineEvidence, ...]
    source_references: tuple[str, ...]
    rationale: str
    conflicts: tuple[str, ...]
    confidence: str
    evidence_status: str
    proposal_status: str
    certified: bool = False


@dataclass(frozen=True)
class FallbackResult:
    triggered: bool
    registry_resolution: DoctrineResolution
    proposal: DoctrineProposal | None
    reason: str


@dataclass(frozen=True)
class CertificationDecision:
    approved: bool
    proposal_id: str
    status: str
    reviewer_id: str | None
    registry_mutated: bool = False
    reason: str = ""


def _proposal_id(entity: SubjectEntityV21, evidence: tuple[DoctrineEvidence, ...]) -> str:
    payload = {
        "matter": entity.matter,
        "proposition_type": entity.proposition_type,
        "timing_intent": entity.timing_intent,
        "roles": [entity.primary_subject.role, entity.counterparty.role if entity.counterparty else None],
        "sources": [(item.source_id, item.reference) for item in evidence],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _complete_semantics(entity: SubjectEntityV21) -> bool:
    if entity.semantic_status.value != "SEMANTIC_STRUCTURE_READY" or entity.matter == "UNRESOLVED":
        return False
    if entity.proposition_type == "WAR_END" and entity.counterparty is None:
        return False
    return entity.primary_subject is not None


def build_proposal(entity: SubjectEntityV21, evidence: tuple[DoctrineEvidence, ...] | None = None) -> DoctrineProposal | None:
    resolution = resolve_doctrine(entity)
    if resolution.doctrine_status != "UNRESOLVED" or not _complete_semantics(entity):
        return None
    evidence = find_doctrine_evidence(entity) if evidence is None else evidence
    if not validate_source_evidence(evidence):
        return None
    supported = [item for item in evidence if item.supported_house_rule]
    houses = tuple({
        "role": entity.primary_subject.role or entity.primary_subject.kind,
        "entity": entity.primary_subject.name,
        "house": int(item.supported_house_rule["radical_house"]),
        "source": item.reference,
    } for item in supported)
    distinct_houses = {item["house"] for item in houses}
    conflicts = ("MULTIPLE_SOURCE_HOUSES",) if len(distinct_houses) > 1 else ()
    if conflicts:
        status = "CONFLICTING_DOCTRINE"
    elif supported:
        status = "EVIDENCE_SUPPORTED"
    else:
        status = "INSUFFICIENT_EVIDENCE"
    proposal_id = _proposal_id(entity, evidence)
    return DoctrineProposal(
        proposal_id=proposal_id,
        semantic_key=entity.matter,
        subject=entity.primary_subject.kind,
        structure="TWO_SIDED_CONFLICT" if entity.proposition_type == "WAR_END" else "SINGLE_TARGET",
        intent=entity.proposition_type,
        required_roles=tuple(item.role for item in (entity.primary_subject, entity.counterparty) if item is not None and item.role),
        candidate_house_bindings=houses,
        derivation_type="RADICAL" if houses else "OTHER_CERTIFIED_MECHANISM",
        perspective_required=resolution.perspective_required,
        source_evidence=evidence,
        source_references=tuple(item.reference for item in evidence),
        rationale="Evidence is surfaced for review only; C58 has no certified contract for this semantic structure.",
        conflicts=conflicts,
        confidence="SOURCE_BACKED" if supported else "NONE",
        evidence_status="PROJECT_APPROVED_SOURCE" if evidence else "NO_SOURCE",
        proposal_status=status,
    )


def resolve_with_fallback(entity: SubjectEntityV21) -> FallbackResult:
    resolution = resolve_doctrine(entity)
    if resolution.doctrine_status != "UNRESOLVED":
        return FallbackResult(False, resolution, None, "REGISTRY_NOT_UNRESOLVED")
    if not _complete_semantics(entity):
        return FallbackResult(False, resolution, None, "SEMANTICS_NOT_COMPLETE")
    proposal = build_proposal(entity)
    # Existing C50 project-success semantics intentionally remain on their
    # legacy fail-closed path until a matching certified contract is reviewed.
    if entity.matter == "PROJECT_SUCCESS":
        return FallbackResult(False, resolution, None, "LEGACY_UNRESOLVED_PATH")
    return FallbackResult(True, resolution, proposal, "UNRESOLVED_DOCTRINE")


def certify_proposal(proposal: DoctrineProposal, *, reviewer_id: str | None = None, approve: bool = False) -> CertificationDecision:
    """Explicit review gate; this function never writes the C58 registry."""
    if not approve:
        return CertificationDecision(False, proposal.proposal_id, "REVIEW_REQUIRED", reviewer_id, reason="Explicit approval is required.")
    if not reviewer_id:
        return CertificationDecision(False, proposal.proposal_id, "REJECTED", None, reason="Reviewer identity is required.")
    if proposal.proposal_status != "EVIDENCE_SUPPORTED" or proposal.conflicts or not validate_source_evidence(proposal.source_evidence):
        return CertificationDecision(False, proposal.proposal_id, "REJECTED", reviewer_id, reason="Proposal lacks conflict-free approved evidence.")
    return CertificationDecision(False, proposal.proposal_id, "CERTIFICATION_CANDIDATE", reviewer_id, reason="Reviewed candidate requires separate doctrine registration/freeze.")


__all__ = ["DoctrineProposal", "FallbackResult", "CertificationDecision", "build_proposal", "resolve_with_fallback", "certify_proposal"]
