import json
from pathlib import Path

from services.horary.house_doctrine import deterministic_target
from services.horary.house_assistant import deterministic_recommendation
from services.horary.models import SubjectPerspective


MATRIX = Path(__file__).parents[2] / "docs" / "HORAR_HOUSE_SELECTION_DOCTRINE_V1.json"


def _subject(relationship="SPOUSE", base=7):
    return SubjectPerspective(
        questioner_perspective="ASTROLOGER_IS_QUERENT",
        querent_role="ASTROLOGER", querent_name="Oleksii",
        subject_name="Daria", relationship=relationship,
        subject_base_house=base, accepted=True, reason="C42.7 explicit subject",
    )


def test_matrix_is_versioned_and_provenanced():
    matrix = json.loads(MATRIX.read_text())
    assert matrix["schema_version"] == "HORAR_HOUSE_SELECTION_DOCTRINE_V1"
    assert matrix["engine_arithmetic"] == "horary_engine.houses.resolve_turned_house"
    assert all(rule.get("source") and rule.get("authority") for rule in matrix["rules"])


def test_direct_targets_are_timing_orthogonal():
    for first, second, house in [
        ("Чи продам я квартиру?", "Коли я продам я квартиру?", 4),
        ("Чи вступлю до університету?", "Коли вступлю до університету?", 9),
        ("Чи одружуся я?", "Коли одружуся я?", 7),
    ]:
        a = deterministic_recommendation(first, questioner_perspective="ASTROLOGER_IS_QUERENT")
        b = deterministic_recommendation(second, questioner_perspective="ASTROLOGER_IS_QUERENT")
        assert a.resulting_radical_house == b.resulting_radical_house == house


def test_derived_subject_rules_stay_engine_owned():
    money = deterministic_recommendation(
        "Коли Даша почне заробляти онлайн?",
        questioner_perspective="ASTROLOGER_IS_QUERENT", subject_perspective=_subject(),
    )
    career = deterministic_recommendation(
        "Коли Даша знайде роботу?",
        questioner_perspective="ASTROLOGER_IS_QUERENT", subject_perspective=_subject(),
    )
    assert money.house_source == "DERIVED" and money.base_house == 7 and money.turned_house == 2 and money.resulting_radical_house == 8
    assert career.house_source == "DERIVED" and career.base_house == 7 and career.turned_house == 10 and career.resulting_radical_house == 4


def test_public_war_remains_doctrine_unresolved():
    rec = deterministic_recommendation(
        "Чи почнеться війна у Німеччині у 2027 році?",
        questioner_perspective="CLIENT_IS_QUERENT", subject_mode="OTHER",
    )
    assert rec.semantic_status == "HOUSE_DOCTRINE_UNRESOLVED"
    assert rec.resulting_radical_house is None
    assert rec.timing_intent == "BY_DEADLINE"
    assert "MUNDANE_HOUSE_DOCTRINE_UNRESOLVED" in rec.reason_codes


def test_no_name_or_timing_can_create_public_house():
    for question in ("Коли почнеться війна у Німеччині?", "Скільки триватиме війна?"):
        rec = deterministic_recommendation(question, questioner_perspective="CLIENT_IS_QUERENT", subject_mode="OTHER")
        assert rec.semantic_status == "HOUSE_DOCTRINE_UNRESOLVED"
        assert rec.resulting_radical_house is None


def test_catalog_has_explicit_source_targets():
    assert deterministic_target("Чи продам я квартиру?").radical_house == 4
    assert deterministic_target("Чи поїду за кордон?").radical_house == 9
