from services.horary.adapter import analyze
from services.horary.explanation import build_user_result
from services.horary.models import EventRequest, HoraryAnalysisRequest, RadicalHouseRequest


def _request(local_datetime: str) -> HoraryAnalysisRequest:
    return HoraryAnalysisRequest(
        question="Чи здам я екзамен?",
        event=EventRequest(
            datetime=local_datetime,
            timezone="Europe/Berlin",
            latitude=51.7559549,
            longitude=11.462134,
            location_name="Aschersleben, Salzlandkreis, Sachsen-Anhalt, Germany",
        ),
        house=RadicalHouseRequest(mode="RADICAL", radical_house=9),
    )


def test_original_and_repeat_real_questions_keep_exam_proposition_identity():
    first = analyze(_request("2026-10-07T15:09:50.972336+02:00")).analysis
    repeat = analyze(_request("2026-10-07T15:56:44.886750+02:00")).analysis

    assert first.proposition_type == repeat.proposition_type == "EXAM_PASS"
    assert first.final_judgment["proposition_type"] == "EXAM_PASS"
    assert first.final_judgment["outcome_status"] == "YES"
    assert repeat.final_judgment["proposition_type"] == "EXAM_PASS"
    assert repeat.final_judgment["outcome_status"] == "NO"
    assert repeat.final_judgment["reason_codes"] == ["VERIFIED_INTERFERENCE_WITHOUT_PERFECTION"]
    assert repeat.perfection["resolution"]["status"] == "NO_VERIFIED_PERFECTION"
    assert repeat.next_moon_contact_evidence["planet"] == "Venus"
    assert repeat.next_moon_contact_evidence["contacted_planet_role"] == "ROLE_UNRESOLVED"
    assert repeat.next_moon_contact_evidence["doctrinal_relevance"] == "ROLE_UNRESOLVED"
    assert "PROHIBITION_VERIFIED" in {
        item["code"] for item in repeat.final_judgment["obstructing_factors"]
    }


def test_exam_pass_no_result_has_structured_ukrainian_reason():
    completed = analyze(_request("2026-10-07T15:56:44.886750+02:00"))
    result = build_user_result(completed)
    assert result["answer_status"] == "NO"
    assert result["answer_label"] == "Ні"
    assert "забороною" in result["judgment_reason"]
    assert result["event"]["intent"] == "EXAM_PASS"


def test_exam_pass_serialization_polarity_is_not_identity():
    completed = analyze(_request("2026-10-07T15:09:50.972336+02:00"))
    analysis = completed.analysis
    for status in ("YES", "NO", "CANNOT_DETERMINE"):
        judgment = {
            "status": status,
            "outcome_status": status,
            "proposition_type": "EXAM_PASS",
            "reason_codes": [],
        }
        projected = analysis.model_copy(update={"final_judgment": judgment})
        from services.horary.models import CompletedAnalysis
        from services.horary.serialization import analysis_sha256

        projected_completed = CompletedAnalysis(
            analysis=projected,
            analysis_sha256=analysis_sha256(projected),
        )
        user_result = build_user_result(projected_completed)
        assert user_result["event"]["intent"] == "EXAM_PASS"
        assert user_result["judgment"] == status

