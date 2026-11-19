from datetime import datetime

from services.horary.adapter import analyze
from services.horary.explanation import build_user_result
from services.horary.models import CompletedAnalysis, EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


CHART = dict(
    datetime="2026-09-26T12:00:00+02:00",
    timezone="Europe/Berlin",
    latitude=51.65,
    longitude=6.62,
)


def _run(year: str):
    question = f"Чи почнеться війна між Німеччиною та Росією у {year} році?"
    entity = classify_subject_entity_v21(question, armed_contact_home_side="Germany")
    request = HoraryAnalysisRequest(
        question=question,
        event=EventRequest(**CHART),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )
    result = analyze(request)
    analysis = result.analysis
    user = build_user_result(CompletedAnalysis(analysis=analysis, analysis_sha256=result.analysis_sha256))
    return result, analysis, user


def test_dynamic_exactness_datetime_and_delta_are_consistent():
    _, analysis, _ = _run("2027")
    route = analysis.final_judgment["valid_future_event_route"]
    exact = analysis.final_judgment["route_evidence"]
    # The dynamic exactness is preserved in the route context; the direct
    # route remains rejected by the current-orb policy.
    assert route["future_exactness_exists"] is True
    assert route["within_current_orb"] is False
    chart_dt = datetime.fromisoformat(analysis.event["utc_datetime"].replace("Z", "+00:00"))
    exact_dt = datetime.fromisoformat(route["future_exactness_datetime"].replace("Z", "+00:00"))
    independent_days = (exact_dt - chart_dt).total_seconds() / 86400
    assert abs(independent_days - route["future_exactness_days"]) < 1e-9
    assert abs(independent_days - 10.59052336262539) < 1e-6
    assert exact["status"] == "NO_PRIMARY_PERFECTION"


def test_current_orb_and_future_exactness_are_separate():
    _, analysis, user = _run("2027")
    route = analysis.final_judgment["valid_future_event_route"]
    assert route["applying"] is True
    assert route["within_current_orb"] is False
    assert route["future_exactness_exists"] is True
    assert route["route_admitted"] is False
    assert "13.2093" in user["technical_details"]["deterministic_reason"]
    assert "exactness" not in user["answer_summary"]
    assert "orb" not in user["answer_summary"]


def test_year_is_a_deadline_qualifier_not_chart_propagation():
    _, a2027, u2027 = _run("2027")
    _, a2028, u2028 = _run("2028")
    assert a2027.subject_entity_v2_1.proposition_type == a2028.subject_entity_v2_1.proposition_type == "WAR_START"
    assert a2027.subject_entity_v2_1.timing_intent == a2028.subject_entity_v2_1.timing_intent
    assert a2027.subject_entity_v2_1.timing_qualifier == "2027"
    assert a2028.subject_entity_v2_1.timing_qualifier == "2028"
    assert a2027.event["utc_datetime"] == a2028.event["utc_datetime"]
    assert a2027.chart["planets"]["Mercury"]["longitude"] == a2028.chart["planets"]["Mercury"]["longitude"]
    assert u2027["deadline"]["status"] == u2028["deadline"]["status"] == "EVENT_NOT_ESTABLISHED"
    assert u2027["deadline"]["requested_year"] == "2027"
    assert u2028["deadline"]["requested_year"] == "2028"


def test_client_explanation_is_plain_and_technical_details_remain_available():
    _, _, user = _run("2027")
    assert user["answer_status"] == "CANNOT_DETERMINE"
    assert "надійно" in user["answer_summary"]
    assert "сигніфікатор" in user["judgment_reason"]
    assert user["technical_details"]["deterministic_reason"]
    assert user["technical_details"]["valid_future_event_route"]["effective_orb_deg"] == 7.0
