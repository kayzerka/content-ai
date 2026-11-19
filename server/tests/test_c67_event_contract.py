from dataclasses import replace
import pytest

from services.horary.event_contract import HoraryEvent, timing_admission


def _event(**overrides):
    base = HoraryEvent(
        event_id="EVENT:JOB:direct",
        proposition_family="JOB_SUCCESS",
        intent="SUCCESS_OF_ACTION",
        event_type="JOB_SUCCESS",
        event_owner="QUESTIONER",
        event_target="JOB",
        doctrine_id="CERTIFIED.JOB",
        selected_perfection_route="DIRECT_PERFECTION",
        perfection_status="DIRECT_PERFECTION_VERIFIED",
        perfection_candidate={"source_planet": "Mercury", "target_planet": "Venus", "degrees_to_perfection": 3.0},
        judgment_status="EVENT_PERFECTS",
        timing_allowed=True,
        timing_distance_source="DIRECT_PERFECTION",
        astronomical_exact_datetime=None,
    )
    return replace(base, **overrides)


def test_certified_event_admits_timing_and_preserves_event_identity():
    event = replace(_event(), timing_eligible=timing_admission(_event())[0])
    timing = event.timing_event()
    assert timing is not None
    assert timing.event_id == event.event_id
    assert timing.perfection_route == event.selected_perfection_route
    assert timing.source_event_id == event.event_id
    assert timing.timing_event_id.startswith("TIMING:" + event.event_id + ":")


def test_missing_event_or_perfection_cannot_admit_timing():
    assert timing_admission(_event(judgment_status="NOT_EVALUABLE"))[0] is False
    assert timing_admission(_event(perfection_status="NOT_EVALUABLE"))[0] is False
    assert timing_admission(_event(timing_distance_source=None))[0] is False


def test_terminal_blocker_invalidates_selected_route_only():
    event = _event(blockers=("PROHIBITION",))
    assert timing_admission(event) == (False, "TERMINAL_BLOCKER")


def test_war_end_without_certified_event_is_fail_closed():
    event = _event(
        event_id="EVENT:WAR_END:NONE",
        proposition_family="WAR_END",
        event_type="WAR_END",
        selected_perfection_route=None,
        perfection_status="NOT_EVALUABLE",
        perfection_candidate=None,
        judgment_status="NOT_EVALUABLE",
        timing_allowed=False,
    )
    assert timing_admission(event) == (False, "PROPOSITION_TIMING_NOT_ALLOWED")
    assert event.timing_event() is None


def test_astronomical_datetime_is_not_horary_result():
    event = _event(astronomical_exact_datetime=None, timing_eligible=True)
    assert event.timing_event() is not None
    assert event.timing_event().astronomical_exact_datetime is None


def test_mismatched_timing_identity_is_rejected():
    with pytest.raises(ValueError, match="source_event_id"):
        from services.horary.event_contract import TimingEvent
        TimingEvent(event_id="EVENT:A", timing_event_id="TIMING:EVENT:A:DIRECT_PERFECTION", source_event_id="EVENT:B", proposition_family="A", event_type="A", perfection_route="DIRECT_PERFECTION")


@pytest.mark.parametrize(
    ("route", "raw", "mechanism"),
    [
        ("TRANSLATION_OF_LIGHT", {
            "status": "TIMING_INPUT_READY", "route_id": "TRANSLATION:r1",
            "mechanism": "TRANSLATION", "source_significator": "Mars",
            "target_significator": "Venus", "source_sign": "Aries",
            "target_sign": "Libra", "source_house": 1, "target_house": 7,
            "source_house_condition": "ANGULAR", "target_house_condition": "ANGULAR",
            "raw_arc_distance_deg": 2.0,
        }, "TRANSLATION"),
        ("COLLECTION_OF_LIGHT", {
            "status": "TIMING_INPUT_READY", "route_id": "COLLECTION:r1",
            "mechanism": "COLLECTION", "primary_a": "Mars", "primary_b": "Venus",
            "primary_a_sign": "Aries", "primary_b_sign": "Libra",
            "primary_a_house": 1, "primary_b_house": 7,
            "primary_a_house_condition": "ANGULAR", "primary_b_house_condition": "ANGULAR",
            "raw_arc_distance_deg": 3.0,
        }, "COLLECTION"),
    ],
)
def test_route_evidence_projection_preserves_canonical_identity(route, raw, mechanism):
    from services.horary.adapter import _canonical_timing_projection
    event = HoraryEvent(
        event_id="EVENT:ROUTE:1", proposition_family="CERTIFIED", intent="WHEN",
        event_type="MATTER", event_owner="QUESTIONER", event_target="MATTER",
        selected_perfection_route=route, perfection_status="CERTIFIED",
        perfection_candidate={"source_planet": "Mars", "target_planet": "Venus"},
        judgment_status="EVENT_PERFECTS", timing_allowed=True,
        timing_eligible=True, timing_distance_source=route,
        timing_context={"route_id": raw["route_id"], "raw_timing_evidence": raw},
    )
    projection = _canonical_timing_projection(event)
    assert projection["mechanism"] == mechanism
    assert projection["source_event_id"] == event.event_id
    assert projection["timing_event_id"] == f"TIMING:{event.event_id}:{route}"
    assert projection["route_id"] == raw["route_id"]
