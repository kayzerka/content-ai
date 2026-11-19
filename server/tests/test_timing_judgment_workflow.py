import pytest

from services.horary.models import (
    FrawleyUnitRangeRequest, FrawleyTimingInputRequest, FrawleyVolitionRequest,
    LillyTimingInputRequest, TimingUnit, TimingVolition,
)


def test_explicit_judgment_inputs_are_valid_transport_contracts():
    lilly = LillyTimingInputRequest(
        route_id="DIRECT:test", matter_scale="PROJECT", selected_unit=TimingUnit.MONTHS,
        accepted=True, reason="Astrologer selected months.",
    )
    frawley = FrawleyTimingInputRequest(
        route_id="DIRECT:test", applying_planet="Mars", applying_planet_accepted=True,
        candidate_unit_range=FrawleyUnitRangeRequest(
            short_unit=TimingUnit.WEEKS, middle_unit=TimingUnit.MONTHS,
            long_unit=TimingUnit.YEARS, accepted=True,
        ),
        volition=FrawleyVolitionRequest(
            state=TimingVolition.NATURAL_PROCESS, accepted=True,
        ),
    )
    assert lilly.route_id == frawley.route_id == "DIRECT:test"


def test_non_consecutive_range_fails_before_engine_execution():
    with pytest.raises(ValueError):
        FrawleyUnitRangeRequest(
            short_unit=TimingUnit.MINUTES, middle_unit=TimingUnit.MONTHS,
            long_unit=TimingUnit.YEARS,
        )


def test_ai_recommendation_cannot_be_accepted():
    with pytest.raises(ValueError):
        LillyTimingInputRequest(
            route_id="DIRECT:test", matter_scale="PROJECT", selected_unit=TimingUnit.MONTHS,
            source="AI_RECOMMENDATION", accepted=True,
        )

