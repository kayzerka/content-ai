from datetime import datetime, timezone

from horary_engine.chart import build_chart

from services.horary.financial_route_dispatch import bind_financial_route, dispatch_financial_route
from services.horary.calculation import calculate
from services.horary.models import ChartCalculationRequest
from services.horary.subject_entity_v21 import (
    EntityRefV21,
    build_financial_obligation_semantic,
    build_company_payment_semantic,
)


def chart():
    return build_chart(datetime(2024, 1, 1, tzinfo=timezone.utc), 50.45, 30.52)


def test_natural_typed_borrowing_end_to_end_preserves_identity():
    entity = build_financial_obligation_semantic(route="BORROWING")
    result = dispatch_financial_route(chart(), entity)
    assert result["binding"]["valid"] is True
    assert result["canonical_route"] == "BORROWING"
    assert result["terminal"]["canonical_route"] == "BORROWING"
    assert result["terminal"]["kernel"]["authority"]["other_party_substance_house"] == 8


def test_natural_typed_bank_loan_end_to_end_preserves_specialization():
    entity = build_financial_obligation_semantic(
        route="BANK_LOAN", lender_type="BANK",
        lender=EntityRefV21(kind="ORGANIZATION", role="BANK"),
    )
    result = dispatch_financial_route(chart(), entity)
    assert result["binding"]["valid"] is True
    assert result["canonical_route"] == "BANK_LOAN"
    assert result["terminal"]["canonical_route"] == "BANK_LOAN"


def test_bank_route_unknown_lender_and_non_borrowing_subtypes_fail_closed():
    bank = build_financial_obligation_semantic(route="BANK_LOAN")
    assert bind_financial_route(bank).reason == "BANK_LENDER_TYPE_REQUIRED"
    approval = build_financial_obligation_semantic(route="BORROWING").model_copy(
        update={"financial_action_subtype": "LOAN_APPROVAL"}
    )
    result = dispatch_financial_route(chart(), approval)
    assert result["terminal"]["outcome"] == "CANNOT_DETERMINE"


def test_other_financial_routes_do_not_cross_route_into_borrowing():
    for route in ("REPAYMENT", "PROPERTY_MORTGAGE", "INSURANCE_PAYMENT", "COMPANY_PAYMENT", "INHERITANCE"):
        entity = build_financial_obligation_semantic(route="BORROWING").model_copy(
            update={"canonical_financial_route": route, "proposition_type": route}
        )
        result = dispatch_financial_route(chart(), entity)
        assert result["terminal"]["outcome"] == "CANNOT_DETERMINE"


def test_calculation_request_reaches_canonical_terminal_serialization():
    for route, lender_type in (("BORROWING", None), ("BANK_LOAN", "BANK")):
        entity = build_financial_obligation_semantic(route=route, lender_type=lender_type)
        request = ChartCalculationRequest(
            question="typed C141 natural financial fixture",
            event={
                "datetime": "2024-01-01T12:00:00+00:00",
                "timezone": "UTC",
                "latitude": 50.45,
                "longitude": 30.52,
            },
            house={"mode": "RADICAL", "radical_house": 1},
            semantic_metadata={"subject_entity_v2_1": entity.model_dump(mode="json")},
        )
        result = calculate(request).analysis
        assert result.doctrine_status == "EVALUATED"
        assert result.final_judgment["canonical_route"] == route
        assert result.final_judgment["terminal"]["kernel"]["route_id"] == route


def test_company_debt_ordinary_counterparty_binds_to_h7_h8_kernel():
    entity = build_company_payment_semantic(
        subtype="COMPANY_DEBT_REPAYMENT_TO_QUERENT",
        payer=EntityRefV21(kind="ORGANIZATION", role="ORDINARY_COUNTERPARTY_DEBTOR"),
        recipient=EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        payment_type="EXISTING_DEBT",
        payer_relationship="ORDINARY_COUNTERPARTY_DEBTOR",
    )
    result = dispatch_financial_route(chart(), entity)
    assert result["binding"]["valid"] is True
    assert result["canonical_route"] == "COMPANY_DEBT_REPAYMENT_TO_QUERENT"
    assert result["terminal"]["kernel"]["authority"]["debtor_house"] == 7
    assert result["terminal"]["kernel"]["authority"]["debtor_money_house"] == 8


def test_company_debt_unresolved_relationship_fails_closed():
    entity = build_company_payment_semantic(
        subtype="COMPANY_DEBT_REPAYMENT_TO_QUERENT",
        payer=EntityRefV21(kind="ORGANIZATION", role="COMPANY"),
        recipient=EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        payment_type="EXISTING_DEBT",
    )
    result = dispatch_financial_route(chart(), entity)
    assert result["binding"]["valid"] is False
    assert result["terminal"]["outcome"] == "CANNOT_DETERMINE"


def test_superior_company_payment_keeps_c137_h10_h11_authority():
    entity = build_company_payment_semantic(
        subtype="SUPERIOR_PAYMENT_TO_QUERENT",
        payer=EntityRefV21(kind="ORGANIZATION", role="EMPLOYER"),
        recipient=EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        payment_type="SALARY_OR_WAGES",
        payer_relationship="SUPERIOR_OR_EMPLOYER_PAYMENT",
    )
    result = dispatch_financial_route(chart(), entity)
    assert result["binding"]["valid"] is True
    assert result["terminal"]["kernel"]["authority"]["payer_house"] == 10
    assert result["terminal"]["kernel"]["authority"]["payer_substance_house"] == 11
