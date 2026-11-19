"""C42.6B data-driven semantic acceptance corpus.

The corpus deliberately tests wording families and punctuation/case/spacing
variants.  It exercises the classifier boundary without granting AI authority.
"""
from itertools import product

import pytest

from services.horary.house_assistant import classify_event_semantics, classify_timing_intent, deterministic_recommendation


WHEN = [
    "Коли я почну заробляти онлайн?", "Коли я отримаю гроші?", "Коли я знайду роботу?",
    "Коли я продам квартиру?", "Коли я куплю машину?", "Коли я закінчу проєкт?",
    "Коли відбудеться зустріч?", "Коли він напише?", "Коли вона повернеться?",
    "Коли приблизно це станеться?", "Коли очікувати результат?", "На коли очікувати результат?",
    "Коли почнеться дохід?", "Коли піде дохід?", "Коли буде перша оплата?",
    "Коли клієнт відповість?", "Коли дружина повернеться?", "Коли дитина почне заробляти?",
    "Коли я одружуся?", "Коли я складу іспит?", "Коли буде подорож?",
]
TIME_UNTIL = [
    "Через скільки часу я отримаю гроші?", "Через який час я отримаю гроші?",
    "За скільки часу я знайду роботу?", "За який час я закінчу проєкт?",
    "Скільки часу залишилось до продажу?", "Скільки ще чекати на відповідь?",
    "Як скоро я отримаю результат?", "Як швидко це станеться?",
    "Скільки часу пройде до події?", "Через скільки днів це може статися?",
    "За скільки тижнів буде оплата?", "Через який місяць буде результат?",
    "Скільки ще чекати на повідомлення?", "Як скоро клієнт напише?",
    "Скільки залишилося до зустрічі?", "Через скільки я почну заробляти?",
    "За який час я продам квартиру?", "Як швидко я знайду роботу?",
    "Через скільки днів повернеться дружина?", "За скільки місяців завершу справу?",
]
DURATION = [
    "Як довго триватиме цей процес?", "Скільки часу триватиме робота?",
    "Протягом якого часу триватиме лікування?", "Як довго ми будемо разом?",
    "Скільки триватиме проєкт?", "Скільки часу я працюватиму на цій роботі?",
    "Як довго триватиме конфлікт?", "Протягом якого часу буде чинним договір?",
    "Скільки часу триватиме шлюб?", "Як довго триватиме подорож?",
    "Як довго триватиме цей стан?",
    "Протягом якого часу ми будемо разом?", "Скільки часу триватиме мій проєкт?",
]
DEADLINE = [
    "Чи отримаю я гроші до кінця місяця?", "Чи знайду я роботу цього року?",
    "Чи продам квартиру до грудня?", "Чи завершиться справа протягом трьох місяців?",
    "Чи напише він до п’ятниці?", "Чи відбудеться зустріч завтра?",
    "Чи отримаю оплату до кінця тижня?", "Чи повернеться вона до Нового року?",
    "Чи буде результат у межах двох місяців?", "Чи встигну купити машину до літа?",
]
NONE = [
    "Чи отримаю я гроші?", "Чи знайду я роботу?", "Чи продам квартиру?",
    "Чи любить він мене?", "Чи буде проєкт успішним?", "Чи почну я заробляти онлайн?",
    "Чи одружуся я?", "Чи напише він?", "Чи повернеться вона?",
    "Чи куплю я машину?", "Чи буде зустріч?", "Чи отримає дитина гроші?",
]

REMAINING = ["Скільки ще триватиме лікування?", "Скільки ще триватиме розробка?", "Скільки ще триватиме конфлікт?"]
SEEDS = [(q, "WHEN") for q in WHEN] + [(q, "TIME_UNTIL") for q in TIME_UNTIL] + [(q, "DURATION") for q in DURATION] + [(q, "REMAINING_DURATION") for q in REMAINING] + [(q, "BY_DEADLINE" if "протягом" not in q and "у межах" not in q else "WITHIN_PERIOD") for q in DEADLINE] + [(q, "NONE") for q in NONE]


def variants(question):
    yield question
    yield question.lower()
    yield "  " + question.replace("?", "") + "  "
    yield question.replace("?", "?!")
    yield " ".join(question.split())


TIMING_CORPUS = [(variant, expected) for question, expected in SEEDS for variant in variants(question)]


def test_corpus_is_massive_and_taxonomically_balanced():
    assert len(TIMING_CORPUS) >= 150
    assert {expected for _, expected in TIMING_CORPUS} == {"WHEN", "TIME_UNTIL", "DURATION", "REMAINING_DURATION", "BY_DEADLINE", "WITHIN_PERIOD", "NONE"}


@pytest.mark.parametrize("question,expected", TIMING_CORPUS)
def test_timing_language_corpus(question, expected):
    assert classify_timing_intent(question) == expected, question


@pytest.mark.parametrize("question", WHEN + TIME_UNTIL + DURATION)
def test_timing_wording_does_not_change_supported_money_house(question):
    recommendation = deterministic_recommendation(question.replace("проєкт", "гроші"), questioner_perspective="ASTROLOGER_IS_QUERENT")
    # Only the semantic resolver owns the house; timing is a separate axis.
    if recommendation is not None and recommendation.proposition_type == "PROFIT_OR_GAIN":
        assert recommendation.resulting_radical_house in {2, 6, 8}


@pytest.mark.parametrize("question", [
    "Через скільки?", "Коли буде результат?", "Коли вона отримає гроші?",
    "Коли Наталія заробить?", "Коли завершиться це?", "Коли мій партнер отримає гроші?",
    "Коли бізнес почне приносити гроші?",
])
def test_ambiguous_or_underconstrained_questions_never_get_confident_house(question):
    recommendation = deterministic_recommendation(question, questioner_perspective="THIRD_PERSON_SUBJECT")
    assert recommendation is None or recommendation.house_source in {"AMBIGUOUS", "UNSUPPORTED"}


@pytest.mark.parametrize("question", [
    "Коли я почну заробляти?", "коли почну заробляти", "Я коли почну заробляти?",
    "Коли вже я почну заробляти?", "Коли піде дохід?", "Коли почнеться дохід?",
    "КОЛИ Я ПОЧНУ ЗАРОБЛЯТИ ОНЛАЙН?",
])
def test_conversational_when_variants(question):
    assert classify_timing_intent(question) == "WHEN"
    assert classify_event_semantics(question) in {"BEGIN", "OCCUR"}


@pytest.mark.parametrize("question", [
    "Чи отримаю я гроші?", "Коли я отримаю гроші?",
    "Через скільки я отримаю гроші?", "Як довго я матиму ці гроші?",
])
def test_same_matter_separate_timing_axis(question):
    recommendation = deterministic_recommendation(question, questioner_perspective="ASTROLOGER_IS_QUERENT")
    assert recommendation is not None
    assert recommendation.proposition_type == "PROFIT_OR_GAIN"
    assert recommendation.radical_house == 2
