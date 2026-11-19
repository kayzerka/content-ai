from services.horary.calculation import calculate
from services.horary.financial_route_dispatch import bind_financial_route, dispatch_financial_route
from services.horary.models import ChartCalculationRequest
from services.horary.subject_entity_v21 import build_repayment_semantic, classify_subject_entity_v21
from horary_engine.chart import build_chart
from datetime import datetime, timezone


def chart():
    return build_chart(datetime(2024, 1, 1, tzinfo=timezone.utc), 50.45, 30.52)


def test_creditor_direction_dispatches_to_c135_and_preserves_repayment_identity():
    entity = build_repayment_semantic(perspective="QUERENT_CREDITOR")
    result = dispatch_financial_route(chart(), entity)
    assert result["canonical_route"] == "REPAYMENT"
    assert result["terminal"]["perspective"] == "QUERENT_CREDITOR"
    assert result["terminal"]["kernel"]["route_id"] == "REPAYMENT"


def test_debtor_and_unknown_remain_c135_fail_closed():
    debtor = dispatch_financial_route(chart(), build_repayment_semantic(perspective="QUERENT_DEBTOR"))
    unknown = dispatch_financial_route(chart(), build_repayment_semantic(perspective="UNKNOWN"))
    assert debtor["terminal"]["kernel"]["reason"] == "REPAYMENT_DEBTOR_DIRECTIONAL_GAP"
    assert unknown["terminal"]["kernel"]["reason"] == "REPAYMENT_PERSPECTIVE_UNKNOWN"


def test_natural_creditor_question_reaches_canonical_serialization():
    entity = classify_subject_entity_v21("Чи поверне брат мені гроші?", questioner_role="CLIENT_IS_QUERENT")
    request = ChartCalculationRequest(
        question="Чи поверне брат мені гроші?",
        event={"datetime": "2024-01-01T12:00:00+00:00", "timezone": "UTC", "latitude": 50.45, "longitude": 30.52},
        house={"mode": "RADICAL", "radical_house": 1},
        semantic_metadata={"subject_entity_v2_1": entity.model_dump(mode="json")},
    )
    result = calculate(request).analysis
    assert result.final_judgment["canonical_route"] == "REPAYMENT"
    assert result.final_judgment["terminal"]["perspective"] == "QUERENT_CREDITOR"


def test_direction_and_cross_route_firewalls_are_fail_closed():
    for route in ("BORROWING", "BANK_LOAN", "COMPANY_PAYMENT", "INSURANCE_PAYMENT", "INHERITANCE", "PROPERTY_MORTGAGE"):
        entity = build_repayment_semantic(perspective="QUERENT_CREDITOR").model_copy(
            update={"canonical_financial_route": route, "proposition_type": route}
        )
        result = dispatch_financial_route(chart(), entity)
        assert result["terminal"]["outcome"] == "CANNOT_DETERMINE"
    assert bind_financial_route(build_repayment_semantic(perspective="UNKNOWN")).to_dict()["perspective"] == "UNKNOWN"
