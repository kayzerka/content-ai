"""C141 canonical financial route binding.

This module validates typed semantic input and delegates astrology to the
frozen Horar C135 kernel.  It never assigns houses or evaluates aspects.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from horary_engine.chart import Chart
from horary_engine.financial_obligation import evaluate_canonical_financial_route
from horary_engine.financial_obligation import FinancialObligationPerspective
from horary_engine.company_payment import (
    CompanyPaymentRelationship,
    CompanyPaymentSubtype,
    evaluate_company_payment,
)
from horary_engine.repayment_capacity import evaluate_repayment_capacity

from .subject_entity_v21 import SubjectEntityV21


@dataclass(frozen=True, slots=True)
class FinancialRouteBinding:
    canonical_route: str
    semantic_subtype: str
    borrower_role: str
    lender_role: str
    lender_type: str | None
    perspective: str | None
    valid: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical_route": self.canonical_route,
            "semantic_subtype": self.semantic_subtype,
            "borrower_role": self.borrower_role,
            "lender_role": self.lender_role,
            "lender_type": self.lender_type,
            "perspective": self.perspective,
            "valid": self.valid,
            "reason": self.reason,
            "provenance": "C141_TYPED_SEMANTIC_ROUTE_BINDING",
        }


def bind_financial_route(entity: SubjectEntityV21) -> FinancialRouteBinding:
    route = entity.canonical_financial_route or (
        "REPAYMENT" if entity.matter == "DEBT_REPAYMENT" else entity.proposition_type
    )
    subtype = entity.financial_action_subtype
    borrower = entity.borrower or entity.primary_subject
    lender = entity.lender or entity.counterparty
    perspective = entity.repayment_perspective
    company_subtype = entity.company_payment_subtype
    if entity.canonical_financial_route == "DEBT_REPAYMENT_CAPACITY" or entity.proposition_type == "DEBT_REPAYMENT_CAPACITY":
        valid = entity.repayment_capacity_predicate == "CAN_I_REPAY"
        return FinancialRouteBinding(
            "DEBT_REPAYMENT_CAPACITY", "DEBT_REPAYMENT_CAPACITY", "QUERENT", "DEBT_OR_CREDIT",
            None, entity.repayment_capacity_predicate, valid,
            "C150R_BINDING_READY" if valid else "CAPACITY_PREDICATE_REQUIRED",
        )
    if (entity.canonical_financial_route == "COMPANY_PAYMENT" or entity.proposition_type == "COMPANY_PAYMENT"):
        relationship = entity.relationship_direction
        if company_subtype not in {item.value for item in CompanyPaymentSubtype}:
            return FinancialRouteBinding("COMPANY_PAYMENT", str(company_subtype), "", "", None, None, False, "COMPANY_PAYMENT_SUBTYPE_REQUIRED")
        if company_subtype == CompanyPaymentSubtype.SUPERIOR_PAYMENT_TO_QUERENT.value:
            valid = relationship == CompanyPaymentRelationship.SUPERIOR_OR_EMPLOYER_PAYMENT.value
            return FinancialRouteBinding(
                company_subtype, company_subtype, "QUERENT", "SUPERIOR", None, relationship,
                valid, "C137_BINDING_READY" if valid else "COMPANY_PAYMENT_RELATIONSHIP_UNRESOLVED",
            )
        if company_subtype == CompanyPaymentSubtype.COMPANY_DEBT_REPAYMENT_TO_QUERENT.value:
            valid = (
                relationship == CompanyPaymentRelationship.ORDINARY_COUNTERPARTY_DEBTOR.value
                and entity.matter_direction == "MONEY_FROM_PAYER_TO_RECIPIENT"
                and entity.payer is not None and entity.recipient is not None
            )
            return FinancialRouteBinding(
                company_subtype, company_subtype, "QUERENT", "ORDINARY_COUNTERPARTY_DEBTOR", None, relationship,
                valid, "C148_BINDING_READY" if valid else "COMPANY_PAYMENT_RELATIONSHIP_UNRESOLVED",
            )
        return FinancialRouteBinding(
            company_subtype, company_subtype, "", "", None, relationship, False,
            "UNSUPPORTED_COMPANY_PAYMENT_DIRECTION",
        )
    if route == "REPAYMENT" and perspective is None:
        def is_querent(ref):
            return ref is not None and (
                ref.proposition_role == "QUERENT"
                or ref.kind == "QUESTIONER"
                or ref.role in {"QUESTIONER", "CLIENT_IS_QUERENT"}
            )
        if is_querent(entity.creditor):
            perspective = "QUERENT_CREDITOR"
        elif is_querent(entity.debtor):
            perspective = "QUERENT_DEBTOR"
        else:
            perspective = "UNKNOWN"
    if route not in {"BORROWING", "BANK_LOAN"}:
        if route != "REPAYMENT":
            return FinancialRouteBinding(str(route), str(subtype), "", "", entity.lender_type, perspective, False, "UNSUPPORTED_FINANCIAL_ROUTE")
    if subtype != "OBTAIN_BORROWED_FUNDS":
        if route != "REPAYMENT" or subtype not in {"REPAYMENT", None}:
            return FinancialRouteBinding(route, str(subtype), "", "", entity.lender_type, perspective, False, "UNSUPPORTED_FINANCIAL_SUBTYPE")
        subtype = "REPAYMENT"
    if route == "REPAYMENT":
        if subtype not in {None, "REPAYMENT"}:
            return FinancialRouteBinding(route, str(subtype), "", "", None, perspective, False, "REPAYMENT_SUBTYPE_REQUIRED")
        valid = perspective in {"QUERENT_CREDITOR", "QUERENT_DEBTOR", "UNKNOWN"}
        return FinancialRouteBinding(route, subtype or "REPAYMENT", "", "", None, perspective, valid, "C142_BINDING_READY" if valid else "UNKNOWN_REPAYMENT_DIRECTION")
    if borrower is None or lender is None:
        return FinancialRouteBinding(route, subtype, "", "", entity.lender_type, perspective, False, "BORROWER_OR_LENDER_MISSING")
    if route == "BANK_LOAN" and entity.lender_type not in {"BANK", "FINANCIAL_INSTITUTION"}:
        return FinancialRouteBinding(route, subtype, borrower.role or "", lender.role or "", entity.lender_type, perspective, False, "BANK_LENDER_TYPE_REQUIRED")
    if route == "BORROWING" and entity.lender_type in {"BANK", "FINANCIAL_INSTITUTION"}:
        return FinancialRouteBinding(route, subtype, borrower.role or "", lender.role or "", entity.lender_type, perspective, False, "BANK_ROUTE_MUST_REMAIN_BANK_LOAN")
    return FinancialRouteBinding(route, subtype, borrower.role or "", lender.role or "", entity.lender_type, perspective, True, "C141_BINDING_READY")


def dispatch_financial_route(chart: Chart, entity: SubjectEntityV21) -> dict[str, Any]:
    binding = bind_financial_route(entity)
    if not binding.valid:
        return {
            "binding": binding.to_dict(),
            "terminal": {
                "outcome": "CANNOT_DETERMINE",
                "reason": binding.reason,
                "clarification_required": binding.reason == "COMPANY_PAYMENT_RELATIONSHIP_UNRESOLVED",
            },
        }
    if binding.canonical_route == "DEBT_REPAYMENT_CAPACITY":
        assessment = evaluate_repayment_capacity(chart)
        return {
            "binding": binding.to_dict(),
            "canonical_route": binding.canonical_route,
            "semantic_subtype": binding.semantic_subtype,
            "terminal": {
                "outcome": assessment.state.value,
                "reason": assessment.reason,
                "assessment": assessment.to_dict(),
            },
        }
    if binding.canonical_route in {
        CompanyPaymentSubtype.SUPERIOR_PAYMENT_TO_QUERENT.value,
        CompanyPaymentSubtype.COMPANY_DEBT_REPAYMENT_TO_QUERENT.value,
    }:
        judgment = evaluate_company_payment(
            chart,
            binding.canonical_route,
            semantic_inputs_certified=True,
            relationship=binding.perspective,
        )
        return {
            "binding": binding.to_dict(),
            "canonical_route": binding.canonical_route,
            "semantic_subtype": binding.semantic_subtype,
            "terminal": {
                "outcome": judgment.outcome,
                "reason": judgment.reason,
                "kernel": {
                    "authority": judgment.authority.to_dict(),
                    "perfection_status": judgment.perfection_status,
                    "verified_mechanisms": list(judgment.verified_mechanisms),
                    "reception_evidence": judgment.reception_evidence,
                    "reason": judgment.reason,
                },
            },
        }
    result = evaluate_canonical_financial_route(
        chart,
        binding.canonical_route,
        lender_type=binding.lender_type,
        semantic_subtype=binding.semantic_subtype,
        perspective=binding.perspective,
    )
    return {
        "binding": binding.to_dict(),
        "canonical_route": binding.canonical_route,
        "semantic_subtype": binding.semantic_subtype,
        "terminal": result.to_dict(),
    }


__all__ = ["FinancialRouteBinding", "bind_financial_route", "dispatch_financial_route"]
