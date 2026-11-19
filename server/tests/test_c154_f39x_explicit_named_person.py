import pytest

from services.horary.house_assistant import deterministic_recommendation
from services.horary.models import SubjectPerspective


def make_subject(base):
    return SubjectPerspective(
        questioner_perspective="CLIENT_IS_QUERENT",
        querent_role="CLIENT",
        subject_name="Путін",
        relationship="OTHER",
        subject_base_house=base,
        base_house_source="EXPLICIT_BASE_HOUSE",
        source="EXPLICIT_ASTROLOGER_SELECTION",
        accepted=base is not None,
        perspective_resolved=True,
        reason="Базовий дім явно встановлено астрологом.",
    )


@pytest.mark.parametrize(
    "base,expected",
    [(1, 8), (7, 2), (10, 5)],
)
def test_explicit_named_person_death_house(base, expected):
    result = deterministic_recommendation(
        "Коли помре Путін?",
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_perspective=make_subject(base),
        subject_mode="OTHER_PERSON",
    )

    assert result.house_source == "DERIVED"
    assert result.base_house == base
    assert result.turned_house == 8
    assert result.resulting_radical_house == expected
    assert result.semantic_status == "HOUSE_RECOMMENDATION_READY"


def test_named_person_without_base_remains_unresolved():
    result = deterministic_recommendation(
        "Коли помре Путін?",
        questioner_perspective="CLIENT_IS_QUERENT",
        subject_perspective=make_subject(None),
        subject_mode="OTHER_PERSON",
    )

    assert result.house_source == "UNSUPPORTED"
    assert result.semantic_status == "HOUSE_DOCTRINE_UNRESOLVED"
    assert result.base_house is None
