"""Simple Instagram lead classification: cold or warm."""

import re


INTEREST_WORDS = (
    "ціна", "вартість", "коштує", "скільки",
    "запис", "записатися", "консультац",
    "навчан", "курс", "сеанс", "сесі",
    "оплат", "хочу", "цікавить",
    "цена", "стоимость", "стоит",
    "сколько", "записаться", "обучен",
    "интересует", "хочу",
    "preis", "kosten", "kostet",
    "beratung", "termin", "kurs",
    "interessiert", "möchte",
    "price", "cost", "booking",
    "consultation", "interested",
)


def classify_lead(event_type: str, text: str) -> str:
    """Return 'warm' only for a question or explicit interest."""
    text = (text or "").strip().lower()

    if not text:
        return "cold"

    # Explicit refusal is not a buying signal.
    refusal_patterns = (
        r"\bне\s+(?:хочу|цікавить|потрібн\w*|буду)\b",
        r"\bне\s+цікаво\b",
        r"\bне\s+интересует\b",
        r"\bне\s+(?:хочу|нужно|надо|буду)\b",
        r"\bnicht\s+interessiert\b",
        r"\bkein\s+interesse\b",
        r"\bnot\s+interested\b",
        r"\bdon.t\s+want\b",
    )

    if any(re.search(pattern, text) for pattern in refusal_patterns):
        return "cold"

    if "?" in text:
        return "warm"

    for word in INTEREST_WORDS:
        if re.search(r"(?<!\w)" + re.escape(word), text):
            return "warm"

    return "cold"


def upgrade_lifecycle(current: str, detected: str) -> str:
    """Never downgrade an existing warm lead."""
    current = (current or "").strip().lower()
    detected = (detected or "").strip().lower()

    if current == "warm":
        return "warm"

    if current not in ("", "cold"):
        return current

    return "warm" if detected == "warm" else "cold"
