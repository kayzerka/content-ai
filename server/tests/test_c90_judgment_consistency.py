from services.horary.adapter import analyze
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest
from services.horary.subject_entity_v21 import classify_subject_entity_v21


QUESTION_2027 = "Чи почнетьься війна Германії з Росією у 2027 році?"


def _analysis():
    entity = classify_subject_entity_v21(QUESTION_2027)
    result = analyze(HoraryAnalysisRequest(
        question=QUESTION_2027,
        event=EventRequest(
            datetime="2026-10-05T04:09:57.345417-04:00",
            timezone="America/Detroit",
            latitude=42.3315509,
            longitude=-83.0466403,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    ))
    return result.analysis


def test_real_2027_war_start_state_and_result_are_consistent():
    analysis = _analysis()
    direct = analysis.perfection["direct"]
    judgment = analysis.final_judgment
    assert analysis.proposition_type == "WAR_START"
    assert [(r["entity"], r["radical_house"]) for r in analysis.event_contract["roles"][:2]] == [
        ("Germany", 10), ("Russia", 7)
    ]
    assert (direct["querent_planet"], direct["quesited_planet"]) == ("Venus", "Jupiter")
    assert direct["status"] == "NO_PRIMARY_PERFECTION"
    assert "separating" in direct["evidence"].lower()
    assert judgment["status"] == "NOT_SHOWN"
    assert judgment["result"] == "NOT_SHOWN"
    assert judgment["outcome_status"] == "NOT_SHOWN"
    assert "PRIMARY_SIGNIFICATORS_SEPARATING" in judgment["reason_codes"]
    assert "NO_PRIMARY_PERFECTION" in judgment["reason_codes"]
    assert "майбутнє зближення" not in judgment["human_reason"].lower()


def test_separating_chart_does_not_change_2028_prevented_fixture():
    question = "Чи почнеться війна Германії з Росією у 2028 році?"
    entity = classify_subject_entity_v21(question)
    result = analyze(HoraryAnalysisRequest(
        question=question,
        event=EventRequest(
            datetime="2026-10-05T02:03:40.518002-04:00",
            timezone="America/Detroit",
            latitude=42.3315509,
            longitude=-83.0466403,
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=1),
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_entity_v2_1=entity,
    ))
    assert result.analysis.final_judgment["status"] == "PREVENTED"
    assert result.analysis.final_judgment["result"] == "PREVENTED"
