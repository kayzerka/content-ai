from datetime import datetime, timezone

from horary_engine.chart import build_chart

from services.horary.financial_route_dispatch import dispatch_financial_route
from services.horary.calculation import calculate
from services.horary.models import ChartCalculationRequest, EventRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import (
    build_repayment_capacity_semantic,
    classify_subject_entity_v21,
)


def test_capacity_semantics_are_distinct_from_future_repayment():
    capacity = classify_subject_entity_v21("Чи зможу я погасити цей кредит?")
    ambiguous = classify_subject_entity_v21("Чи поверну я борг?")
    assert capacity.proposition_type == "DEBT_REPAYMENT_CAPACITY"
    assert capacity.repayment_capacity_predicate == "CAN_I_REPAY"
    assert ambiguous.semantic_status.value == "PROPOSITION_CLARIFICATION_REQUIRED"


def test_capacity_dispatch_serializes_non_binary_assessment():
    chart = build_chart(datetime(2024, 1, 5, tzinfo=timezone.utc), 50.45, 30.52)
    result = dispatch_financial_route(chart, build_repayment_capacity_semantic())
    assert result["canonical_route"] == "DEBT_REPAYMENT_CAPACITY"
    assert result["terminal"]["outcome"] == "CAPACITY_SUPPORTED"
    assert result["terminal"]["assessment"]["authority"]["querent_resources_house"] == 2


def test_capacity_does_not_reclassify_borrowing():
    borrowing = classify_subject_entity_v21("Чи дадуть мені кредит?")
    assert borrowing.proposition_type == "BORROWING"


def test_capacity_natural_calculation_serializes_typed_assessment():
    entity = classify_subject_entity_v21("Чи зможу я погасити цей кредит?")
    request = ChartCalculationRequest(
        question="Чи зможу я погасити цей кредит?",
        event=EventRequest(
            datetime="2024-01-05T00:00:00+00:00", timezone="UTC",
            latitude=50.45, longitude=30.52, location_name="test",
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=2),
        semantic_metadata={
            "semantic_status": "SEMANTIC_STRUCTURE_READY",
            "subject_entity_v2_1": entity.model_dump(mode="json"),
            "proposition_type": entity.proposition_type,
        },
    )
    analysis = calculate(request).analysis
    terminal = analysis.final_judgment["terminal"]
    assert analysis.semantic_metadata["subject_entity_v2_1"]["proposition_type"] == "DEBT_REPAYMENT_CAPACITY"
    assert terminal["outcome"] == "CAPACITY_SUPPORTED"
    assert terminal["assessment"]["authority"]["debt_credit_house"] == 8
    assert analysis.perfection["status"] == "CAPACITY_SUPPORTED"
