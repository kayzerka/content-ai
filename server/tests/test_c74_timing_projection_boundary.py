from datetime import datetime, timezone

from horary_engine.dual_timing_inputs import LillyTimingJudgmentInput, TimingUnit
from horary_engine.lilly_direct_timing import resolve_lilly_direct_timing


def test_c74_lilly_mapping_projection_preserves_certified_calendar_result():
    """Canonical adapter projections are mappings, not legacy evidence objects."""
    evidence = {
        "route_id": "DIRECT:C74-FIXTURE",
        "status": "TIMING_INPUT_READY",
        "mechanism": "DIRECT",
        "querent": "Venus",
        "quesited": "Sun",
        "aspect": "CONJUNCTION",
        "raw_arc_distance_deg": 2.5,
        "querent_sign": "Aries",
        "quesited_sign": "Aries",
        "querent_house": 1,
        "quesited_house": 1,
        "querent_house_condition": "ANGULAR",
        "quesited_house_condition": "ANGULAR",
    }
    result = resolve_lilly_direct_timing(
        evidence,
        LillyTimingJudgmentInput(
            "DIRECT:C74-FIXTURE",
            matter_scale="PROJECT",
            selected_unit=TimingUnit.DAYS,
            accepted=True,
            reason="C74 accepted direct timing fixture",
        ),
        intent="WHEN",
        reference_epoch=datetime(2026, 1, 3, 12, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    assert result.status.value == "LILLY_TIMING_CERTIFIED"
    assert result.calendar_projection is not None
    assert result.calendar_projection.status.value == "PROJECTED_WINDOW"
