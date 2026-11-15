"""Deterministic binder from V2.1 semantics to multi-role Engine evidence."""
from __future__ import annotations

from typing import Any

from horary_engine.multi_role import HoraryPropositionV1, PropositionFamily, resolve_multi_role_proposition

CERTIFIED_BASES = {
    "QUESTIONER": 1, "SPOUSE": 7, "CHILD": 5,
    "MOTHER": 10, "FATHER": 4, "BROTHER": 3, "SISTER": 3, "SIBLING": 3, "FRIEND": 11,
}


def _ref(entity):
    return entity.model_dump(mode="json") if entity is not None else None


def build_directional_proposition(entity) -> tuple[HoraryPropositionV1 | None, tuple[dict[str, Any], ...], str]:
    """Bind only certified person bases; never invent a house or judgment."""
    if entity.matter not in {"DEBT", "DEBT_REPAYMENT"}:
        return None, (), "PROPOSITION_FAMILY_NOT_APPLICABLE"
    refs = {"primary": entity.primary_subject, "counterparty": entity.counterparty, "owner": entity.financial_owner, "debtor": entity.debtor, "creditor": entity.creditor}
    specs = []
    role_order = [("questioner", "QUESTIONER", "questioner"), ("creditor", "CREDITOR", "creditor"), ("owned_money", "OWNED_MONEY", "financial_owner"), ("debtor", "DEBTOR", "debtor"), ("debtor_resources", "DEBTOR_RESOURCES", "debtor"), ("payer", "PAYER", "payer"), ("recipient", "RECIPIENT", "recipient")]
    for role_id, role_type, attr in role_order:
        ref = getattr(entity, attr, None)
        if attr == "questioner":
            ref = {"kind": "QUESTIONER", "role": entity.questioner.get("role"), "source": "SEMANTIC_CLASSIFICATION"}
        if ref is None:
            continue
        role = (ref.get("role") or ref.get("kind")) if isinstance(ref, dict) else (ref.role or ref.kind)
        base = CERTIFIED_BASES.get(role)
        if (ref.get("kind") if isinstance(ref, dict) else ref.kind) == "QUESTIONER" or role == "CLIENT_IS_QUERENT":
            base = 1
        if base is None and role_type in {"CREDITOR", "DEBTOR", "OWNED_MONEY", "DEBTOR_RESOURCES"}:
            return None, (), "PROPOSITION_DOCTRINE_UNRESOLVED"
        if role_type in {"OWNED_MONEY", "DEBTOR_RESOURCES"}:
            specs.append({"role_id": role_id, "role_type": role_type, "entity_ref": ref if isinstance(ref, dict) else ref.model_dump(mode="json"), "base_house": base, "relative_house": 2, "doctrine_rule_id": "C42.15D_PERSON_INCOME_H2"})
        elif base is not None:
            specs.append({"role_id": role_id, "role_type": role_type, "entity_ref": ref if isinstance(ref, dict) else ref.model_dump(mode="json"), "base_house": base, "relative_house": None, "doctrine_rule_id": "C42.15D_BASE_" + str(role) + "_H" + str(base)})
    if not specs:
        return None, (), "PROPOSITION_DOCTRINE_UNRESOLVED"
    proposition = HoraryPropositionV1("HORARY_PROPOSITION_V1", PropositionFamily.MULTI_ROLE_DIRECTIONAL.value, _ref(entity.primary_subject), _ref(entity.counterparty), _ref(entity.object_entity), (), entity.matter_direction, entity.context, entity.timing_intent, "C42.18_MULTI_ROLE_EVIDENCE_V1", "C42.18", "MULTI_ROLE_JUDGMENT_NOT_CERTIFIED", ())
    return proposition, tuple(specs), "MULTI_ROLE_READY_FOR_EVIDENCE"


def resolve_directional_proposition(entity, chart):
    proposition, specs, status = build_directional_proposition(entity)
    if proposition is None:
        return None, status
    return resolve_multi_role_proposition(chart=chart, proposition=proposition, role_specs=specs), status
