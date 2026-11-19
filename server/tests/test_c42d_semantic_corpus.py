import json
from pathlib import Path

from services.horary.house_assistant import deterministic_recommendation
from services.horary.models import SubjectPerspective

CORPUS = Path(__file__).parents[2] / "docs" / "C42.6D_SEMANTIC_CORPUS.json"

def _subject(case):
    raw = case.get("subject_perspective")
    if not raw:
        return None
    return SubjectPerspective(
        questioner_perspective=case["questioner_perspective"],
        querent_role="CLIENT" if case["questioner_perspective"] == "CLIENT_IS_QUERENT" else "ASTROLOGER",
        querent_name="Dasha",
        subject_name="Subject",
        relationship=raw["relationship"],
        subject_base_house=raw["subject_base_house"],
        accepted=raw["accepted"], explicit=True, reason="C42.6D corpus",
        source="EXPLICIT_ASTROLOGER_SELECTION",
    )

def test_c42d_corpus_has_broad_deterministic_coverage():
    cases = json.loads(CORPUS.read_text())
    assert len(cases) >= 300
    assert len({c["family"] for c in cases}) >= 15

def test_c42d_corpus_matches_policy():
    cases = json.loads(CORPUS.read_text())
    mismatches = []
    for case in cases:
        rec = deterministic_recommendation(
            case["question"],
            questioner_perspective=case["questioner_perspective"],
            subject_mode=case["subject_mode"],
            subject_perspective=_subject(case),
        )
        expected = case["expected"]
        # A deterministic miss is delegated to the semantic provider in the
        # route; for corpus accounting it is a semantic clarification state,
        # never an automatic house recommendation.
        actual_status = rec.semantic_status if rec else "SEMANTICALLY_UNCLEAR"
        actual_matter = rec.matter_role if rec else None
        actual_timing = rec.timing_intent if rec else "NONE"
        if actual_status != expected["status"] or actual_timing != expected["timing_intent"]:
            mismatches.append((case["case_id"], actual_status, expected["status"], actual_timing, expected["timing_intent"]))
        expected_house = expected.get("house")
        actual_house = rec.resulting_radical_house if rec else None
        if actual_house != expected_house:
            mismatches.append((case["case_id"], "house", actual_house, expected_house))
    assert not mismatches, mismatches

def test_c42d_war_is_understood_but_house_doctrine_is_explicitly_unresolved():
    rec = deterministic_recommendation(
        "Чи почнеться війна у Німеччині у 2027 році?",
        questioner_perspective="CLIENT_IS_QUERENT", subject_mode="OTHER",
    )
    assert rec.semantic_status == "HOUSE_DOCTRINE_UNRESOLVED"
    assert rec.matter_role == "armed conflict"
    assert rec.subject_role == "COUNTRY_OR_PUBLIC_EVENT"
    assert rec.entity_type == "COUNTRY_OR_PUBLIC_EVENT"
    assert rec.timing_intent == "BY_DEADLINE"
    assert rec.house_source == "UNSUPPORTED"
    assert rec.resulting_radical_house is None

def test_c42d_timing_qualifier_does_not_change_income_house():
    a = deterministic_recommendation("Коли я почну заробляти онлайн?")
    b = deterministic_recommendation("Чи почну я заробляти онлайн?")
    assert a.radical_house == b.radical_house == 2
    assert a.matter_role == b.matter_role == "querent financial gain"
    assert a.timing_intent == "WHEN"
    assert b.timing_intent == "NONE"
