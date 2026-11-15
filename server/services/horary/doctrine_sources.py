"""Read-only retrieval from project-approved doctrine artifacts.

This layer deliberately does not browse the web, call a model, or write the
certified registry.  It exposes source evidence for a separate proposal and
review lifecycle.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .subject_entity_v21 import SubjectEntityV21


PROJECT_ROOT = Path(__file__).resolve().parents[3]
HOUSE_SOURCE = PROJECT_ROOT / "docs" / "HORAR_HOUSE_SELECTION_DOCTRINE_V1.json"
ROLE_SOURCE = PROJECT_ROOT / "docs" / "C42.37_ROLE_BINDING.json"
PERSON_SOURCE = PROJECT_ROOT / "docs" / "C42.15D_CERTIFIED_RULES.json"


@dataclass(frozen=True)
class DoctrineEvidence:
    source_id: str
    source_type: str
    reference: str
    normalized_rule: str
    supported_house_rule: dict[str, Any] | None
    relevance: str
    provenance: str


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _matter_code(entity: SubjectEntityV21) -> str:
    return {
        "INCOME": "MONEY",
        "CAREER": "CAREER",
        "RELATIONSHIP": "RELATIONSHIP",
        "PROPERTY": "PROPERTY",
        "FRIEND_OR_ALLY": "FRIEND_OR_ALLY",
        "own project completion": "CAREER",
    }.get(entity.matter, entity.matter)


def find_doctrine_evidence(entity: SubjectEntityV21) -> tuple[DoctrineEvidence, ...]:
    """Return only evidence present in approved repository artifacts."""
    house = _load(HOUSE_SOURCE)
    code = _matter_code(entity)
    evidence: list[DoctrineEvidence] = []
    for rule in house.get("rules", []):
        if rule.get("matter_code") != code:
            continue
        source = str(rule.get("source", ""))
        evidence.append(DoctrineEvidence(
            source_id="HORAR_HOUSE_SELECTION_DOCTRINE_V1",
            source_type="PROJECT_APPROVED_LILLY_SOURCE",
            reference=source,
            normalized_rule=f"{code} → {rule.get('base_house_rule')} H{rule.get('radical_house')}",
            supported_house_rule=rule if rule.get("supported") is True and rule.get("radical_house") else None,
            relevance="semantic matter matches approved house-selection matrix",
            provenance="PROJECT_APPROVED_LILLY_SOURCE",
        ))
    if entity.matter == "ARMED_CONFLICT":
        # The project source explicitly records the public-event boundary;
        # this is evidence of an unresolved boundary, never an H7 guess.
        rule = next((r for r in house.get("rules", []) if r.get("matter_code") == "PUBLIC_EVENT"), None)
        if rule:
            evidence.append(DoctrineEvidence(
                source_id="HORAR_HOUSE_SELECTION_DOCTRINE_V1",
                source_type="PROJECT_APPROVED_LILLY_SOURCE",
                reference=str(rule.get("source")),
                normalized_rule="PUBLIC_EVENT house selection remains unresolved",
                supported_house_rule=None,
                relevance="armed-conflict/public-event boundary",
                provenance="PROJECT_APPROVED_LILLY_SOURCE",
            ))
    return tuple(evidence)


def validate_source_evidence(evidence: tuple[DoctrineEvidence, ...]) -> bool:
    """Reject unknown/fabricated source identities and references."""
    valid_ids = {
        "HORAR_HOUSE_SELECTION_DOCTRINE_V1",
        "C42.37_ROLE_BINDING",
        "C42.15D_PERSON_DOCTRINE_V1",
    }
    approved_references = {
        str(rule.get("source"))
        for rule in _load(HOUSE_SOURCE).get("rules", [])
        if rule.get("source")
    }
    approved_references.update({
        str(rule.get("rule_id"))
        for rule in _load(ROLE_SOURCE).get("rules", [])
        if rule.get("rule_id")
    })
    approved_references.update({
        str(rule.get("rule_id"))
        for rule in _load(PERSON_SOURCE).get("matter_rules", [])
        if rule.get("rule_id")
    })
    return all(
        item.source_id in valid_ids
        and item.provenance in {"PROJECT_APPROVED_LILLY_SOURCE", "PROJECT_FROZEN_DOCTRINE"}
        and item.reference in approved_references
        for item in evidence
    )


__all__ = ["DoctrineEvidence", "find_doctrine_evidence", "validate_source_evidence"]
