from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


def _analysis(question, moment):
    entity = classify_subject_entity_v21(question)
    return analyze(HoraryAnalysisRequest(
        question=question,
        event=EventRequest(
            datetime=moment,
            timezone="America/Detroit",
            latitude=42.3315509,
            longitude=-83.0466403,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    )).analysis


def test_real_2027_route_truth_is_false_false_false_and_c95_marks_not_shown():
    analysis = _analysis(
        "Чи почнетьься війна Германії з Росією у 2027 році?",
        "2026-10-05T04:09:57.345417-04:00",
    )
    judgment = analysis.final_judgment
    assert judgment["route_truth"]["direct"] == "FALSE"
    assert judgment["route_truth"]["translation"] == "FALSE"
    assert judgment["route_truth"]["collection"] == "FALSE"
    assert judgment["route_truth"]["event_level_negation"] == "NOT_SHOWN_BY_EXHAUSTED_CERTIFIED_ROUTES"
    assert judgment["status"] == "NOT_SHOWN"


def test_2028_admitted_prohibition_remains_prevented():
    analysis = _analysis(
        "Чи почнетьься війна Германії з Росією у 2028 році?",
        "2026-10-05T02:03:40.518002-04:00",
    )
    assert analysis.final_judgment["status"] == "PREVENTED"
    assert analysis.final_judgment["route_truth"]["direct"] == "TRUE"


def test_not_evaluable_route_is_unknown_not_false():
    from services.horary.war_start import evaluate_war_start_threshold
    result = evaluate_war_start_threshold(
        {
            "proposition_type": "WAR_START",
            "role_bindings": [
                {"role": "COUNTRY_STATE", "radical_house": 10},
                {"role": "OPPOSING_SIDE", "radical_house": 7},
            ],
        },
        direct_verified=False,
        selected_route=None,
        direct_evidence={"status": "NOT_EVALUABLE"},
        resolution_status="NOT_EVALUABLE",
    )
    assert result["route_truth"]["direct"] == "UNKNOWN"
