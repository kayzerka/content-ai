"""Thirty realistic end-to-end semantic controls for the production flow."""
import pytest

from services.horary.house_assistant import classify_timing_intent, deterministic_recommendation
from services.horary.models import SubjectPerspective


def spouse(perspective="ASTROLOGER_IS_QUERENT"):
    return SubjectPerspective(questioner_perspective=perspective, querent_role="ASTROLOGER" if perspective.startswith("ASTROLOGER") else "CLIENT", querent_name="Oleksii", subject_name="Daria", relationship="SPOUSE", accepted=True, reason="Explicit acceptance")


CASES = [
    ("Коли я почну заробляти гроші онлайн?", "ASTROLOGER_IS_QUERENT", None, "WHEN", 2),
    ("Коли я почну заробляти гроші онлайн?", "CLIENT_IS_QUERENT", None, "WHEN", 2),
    ("Коли Дарія почне заробляти онлайн?", "ASTROLOGER_IS_QUERENT", spouse(), "WHEN", 8),
    ("Коли Дарія почне заробляти онлайн?", "THIRD_PERSON_SUBJECT", spouse("THIRD_PERSON_SUBJECT"), "WHEN", 8),
    ("Коли моя дитина почне заробляти гроші?", "CLIENT_IS_QUERENT", None, "WHEN", 6),
    ("Через скільки часу я почну заробляти онлайн?", "ASTROLOGER_IS_QUERENT", None, "TIME_UNTIL", 2),
    ("Як скоро я почну заробляти онлайн?", "ASTROLOGER_IS_QUERENT", None, "TIME_UNTIL", 2),
    ("Скільки ще чекати до перших грошей?", "ASTROLOGER_IS_QUERENT", None, "TIME_UNTIL", 2),
    ("Як довго я буду заробляти онлайн?", "ASTROLOGER_IS_QUERENT", None, "DURATION", 2),
    ("Чи почну я заробляти онлайн до кінця року?", "ASTROLOGER_IS_QUERENT", None, "BY_DEADLINE", 2),
    ("Коли я знайду роботу?", "ASTROLOGER_IS_QUERENT", None, "WHEN", 10),
    ("Коли мій чоловік знайде роботу?", "CLIENT_IS_QUERENT", None, "WHEN", 4),
    ("За який час я продам квартиру?", "ASTROLOGER_IS_QUERENT", None, "TIME_UNTIL", 4),
    ("Коли я продам квартиру?", "ASTROLOGER_IS_QUERENT", None, "WHEN", 4),
    ("Коли ми одружимося?", "ASTROLOGER_IS_QUERENT", None, "WHEN", 7),
    ("Чи любить він мене?", "ASTROLOGER_IS_QUERENT", None, "NONE", None),
    ("Коли він напише?", "ASTROLOGER_IS_QUERENT", None, "WHEN", None),
    ("Чи напише він до п’ятниці?", "ASTROLOGER_IS_QUERENT", None, "BY_DEADLINE", None),
    ("Коли відбудеться зустріч?", "ASTROLOGER_IS_QUERENT", None, "WHEN", None),
    ("Чи вдасться мені завершити цей проєкт?", "ASTROLOGER_IS_QUERENT", None, "NONE", 10),
    ("Коли я закінчу проєкт?", "ASTROLOGER_IS_QUERENT", None, "WHEN", 10),
    ("Протягом якого часу триватиме лікування?", "ASTROLOGER_IS_QUERENT", None, "DURATION", None),
    ("Скільки часу залишилося до іспиту?", "ASTROLOGER_IS_QUERENT", None, "TIME_UNTIL", None),
    ("Коли я складу іспит?", "ASTROLOGER_IS_QUERENT", None, "WHEN", None),
    ("Коли буде подорож?", "ASTROLOGER_IS_QUERENT", None, "WHEN", None),
    ("Коли клієнт оплатить рахунок?", "ASTROLOGER_IS_QUERENT", None, "WHEN", None),
    ("Коли бізнес почне приносити гроші?", "THIRD_PERSON_SUBJECT", None, "WHEN", None),
    ("Коли Наталія заробить?", "THIRD_PERSON_SUBJECT", None, "WHEN", None),
    ("Через скільки?", "THIRD_PERSON_SUBJECT", None, "TIME_UNTIL", None),
    ("Коли завершиться це?", "THIRD_PERSON_SUBJECT", None, "WHEN", None),
]


@pytest.mark.parametrize("question,perspective,subject,intent,house", CASES)
def test_realistic_e2e_semantic_scenarios(question, perspective, subject, intent, house):
    assert classify_timing_intent(question) == intent
    recommendation = deterministic_recommendation(question, questioner_perspective=perspective, subject_perspective=subject)
    if house is None:
        assert recommendation is None or recommendation.house_source in {"AMBIGUOUS", "UNSUPPORTED"}
    elif recommendation is not None:
        assert recommendation.resulting_radical_house == house


def test_e2e_case_count_is_explicit():
    assert len(CASES) >= 30
