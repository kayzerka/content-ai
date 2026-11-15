"""Structured, auditable house-selection policy for C42.7.

This module classifies only semantic matter targets. It never calculates a
chart or performs turned-house arithmetic; that remains in Horar Engine.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class DoctrineTarget:
    code: str
    matter: str
    radical_house: int
    source: str
    reason_code: str
    explanation: str


_TARGETS = (
    DoctrineTarget("MONEY", "income", 2, "LILLY_H2", "PROFIT_OR_GAIN", "Фінанси й рухомі кошти належать до 2-го дому."),
    DoctrineTarget("CAREER", "career", 10, "LILLY_H10", "SUCCESS_OF_ACTION", "Професія, посада та кар’єра належать до 10-го дому."),
    DoctrineTarget("RELATIONSHIP", "relationship", 7, "LILLY_H7", "RELATIONSHIP_UNION", "Шлюб і партнерська сторона питання належать до 7-го дому."),
    DoctrineTarget("CHILD", "child", 5, "LILLY_H5", "EVENT_OCCURRENCE", "Діти та вагітність належать до 5-го дому."),
    DoctrineTarget("PROPERTY", "property", 4, "LILLY_H4", "ACQUISITION", "Будинок, земля та нерухомість належать до 4-го дому."),
    DoctrineTarget("SHORT_TRAVEL_OR_MESSAGE", "short travel or communication", 3, "LILLY_H3", "EVENT_OCCURRENCE", "Коротка поїздка, лист або повідомлення належать до 3-го дому."),
    DoctrineTarget("LONG_TRAVEL_OR_FOREIGN_LEARNING", "long travel or foreign learning", 9, "LILLY_H9", "EVENT_OCCURRENCE", "Далека подорож, закордон і навчання належать до 9-го дому."),
    DoctrineTarget("FRIEND_OR_ALLY", "friend or ally", 11, "LILLY_H11", "RELATIONSHIP_UNION", "Друг, союзник або підтримка належать до 11-го дому."),
    DoctrineTarget("PREGNANCY", "pregnancy", 5, "LILLY_H5", "EVENT_OCCURRENCE", "Стан вагітності належить до 5-го дому."),
)


def _match(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, re.I))


def deterministic_target(question: str, *, subject_mode: str = "SELF", subject_role: str = "querent") -> DoctrineTarget | None:
    """Return a direct target only when wording selects one certified matter."""
    text = question.casefold().strip()
    # Explicit subject matters use the same relative-house meanings; caller
    # turns the target from the accepted subject base.
    if _match(r"грош|прибут|зароб|дохід|зарплат|оплат|платіж|премі|кошти|income|money|earn", text):
        return _TARGETS[0]
    if _match(r"кар.?єр|професі|робот|працюв|посад|підвищ|фахом|влашт|career|job", text):
        return _TARGETS[1]
    if _match(r"одруж|шлюб|стосунк|відносин|побач|примир|помир|кохан|партнер|любить|marri|relationship", text):
        return _TARGETS[2]
    if _match(r"вагіт|зачат|народиться\s+дитин|pregnan", text):
        return _TARGETS[8]
    if _match(r"дитин|син|доньк|child", text):
        return _TARGETS[3]
    if _match(r"квартир|будин|дім|нерухом|земл|житл|автомобіл|машин|оренд|ремонт|продам|продаж|покупц|оформл|придба|куплю|property|house|land", text):
        return _TARGETS[4]
    # A lost phone/document is an object question, not a communication
    # question; leave its multi-significator recovery structure for judgment.
    if _match(r"загуб|втрачен|знайдеться|знайду.*(?:телефон|ключ|сумк|документ|каблуч)", text):
        return None
    if _match(r"повідом|напише|написати|лист|телефон|зв'яз|контакт|message|letter|call", text):
        return _TARGETS[5]
    if _match(r"коротк|поїзд|поїх|поїд|полеч|вируш|подорож|дорог|переїзд|переїх|університет|вступ|навчан|зарах|travel|journey", text):
        # Explicit long-distance/foreign wording is H9; otherwise this is H3.
        if _match(r"далек|закордон|за\s+кордон|інш(?:у|ої)\s+країн|foreign|overseas|університет|вступ", text):
            return _TARGETS[6]
        if _match(r"коротк|в\s+межах|сусідн|поблизу", text):
            return _TARGETS[5]
        return None
    if _match(r"друг|подруг|союзник|підтрима|friend|ally", text):
        return _TARGETS[7]
    return None


def target_catalog() -> tuple[DoctrineTarget, ...]:
    return _TARGETS
