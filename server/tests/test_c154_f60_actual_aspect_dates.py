"""C154-F60: astronomical contact evidence stays separate from horary timing."""

from datetime import datetime

from services.horary.adapter import analyze
from services.horary.models import ChartCalculationRequest
from test_c154_f45_semantic_judgment_pipeline import _apply_payload


def _explicit_dual_payload():
    payload = _apply_payload()
    payload["semantic_metadata"]["proposition"] = {
        "lilly_subject_base_house": 10,
        "lilly_event_house": 5,
        "frawley_subject_role": "FOREIGN_RULER",
        "foreign_context_confirmed": True,
    }
    return payload


def test_c154_f60_real_mercury_mars_contact_is_exposed_without_event_timing():
    analysis = analyze(
        ChartCalculationRequest.model_validate(_explicit_dual_payload())
    ).analysis
    lilly = analysis.doctrine_engine_results["lilly"]
    frawley = analysis.doctrine_engine_results["frawley"]
    aspect = lilly["aspect_diagnostics"]

    assert aspect["planet_a"] == "Mercury"
    assert aspect["planet_b"] == "Mars"
    assert aspect["dynamic_ephemeris_verified"] is True
    assert aspect["astronomical_aspect_date"].startswith("2026-10-02T09:14")
    assert aspect["astronomical_aspect_date_local"].startswith("2026-10-02T11:14")
    assert abs(aspect["degrees_to_exactness"] - 8.007320447302817) < 1e-6
    assert aspect["perfection_admitted"] is False
    assert aspect["horary_event_timing_candidate"] is None
    assert "OUTSIDE" in aspect["timing_rejection_reason"]

    # Frawley's primary H6→H1 route is Mars/Mars.  It must not invent a
    # self-aspect; the independent H6→H8 diagnostic carries Mercury/Mars.
    primary = frawley["aspect_diagnostics"]
    assert primary["timing_rejection_reason"] == "SELF_ASPECT_NOT_APPLICABLE"
    additional = frawley["additional_event_results"][0]["aspect_diagnostics"]
    assert additional["astronomical_aspect_date"] == aspect["astronomical_aspect_date"]
    assert additional["perfection_admitted"] is False


def test_c154_f60_dates_are_serializable_and_not_death_dates():
    analysis = analyze(
        ChartCalculationRequest.model_validate(_explicit_dual_payload())
    ).analysis
    result = analysis.model_dump(mode="json")
    lilly_date = result["doctrine_engine_results"]["lilly"]["aspect_diagnostics"]["astronomical_aspect_date"]
    datetime.fromisoformat(lilly_date.replace("Z", "+00:00"))
    assert result["doctrine_engine_results"]["lilly"]["aspect_diagnostics"]["horary_event_timing_candidate"] is None
