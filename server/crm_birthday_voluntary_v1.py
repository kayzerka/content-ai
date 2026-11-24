"""Voluntary birthday capture for CRM contacts. No outbound messaging."""

import re
from crm_birthday_capture_v1 import parse_birthday

SELF_BIRTHDAY = re.compile(
    r"(?:"
    r"(?:моя|мій|мое|мой)\s+"
    r"(?:дата\s+)?(?:народження|рождения|день\s+народження|день\s+рождения)"
    r"|"
    r"(?:я\s+народився|я\s+народилася|я\s+родился|я\s+родилась)"
    r"|"
    r"(?:my\s+(?:date\s+of\s+birth|birthday|dob))"
    r"|"
    r"(?:ich\s+bin\s+(?:am\s+)?\d{1,2}[.]"
    r"|mein\s+geburtsdatum)"
    r")",
    re.IGNORECASE,
)

def capture_voluntary_birthday(db, *, contact_id, text):
    if not isinstance(text, str) or not text.strip():
        return "no_text"

    if len(text) > 1000:
        return "text_too_long"

    explicit = bool(SELF_BIRTHDAY.search(text))

    import re

    standalone = bool(re.fullmatch(
        r"\s*\d{1,2}[./-]\d{1,2}[./-]\d{4}\s*",
        text,
    ))

    # Structured birth data: DD.MM.YYYY + city + local birth time.
    # This is intentionally stricter than accepting any date in a message.
    structured_date = bool(re.fullmatch(
        r"\s*\d{1,2}[./-]\d{1,2}[./-]\d{4}"
        r"\s+[\wА-Яа-яІіЇїЄє'’-]{2,40}"
        r"(?:[ ,]+[\wА-Яа-яІіЇїЄє'’-]{1,40}){0,3}"
        r"\s+(?:в|о)\s+\d{1,2}[.:]\d{2}\s*",
        text,
        re.IGNORECASE,
    ))

    non_birthday_context = re.search(
        r"\b(?:запис|консультац|бронюван|"
        r"appointment|booking|termin)\w*\b",
        text,
        re.IGNORECASE,
    )

    if non_birthday_context:
        structured_date = False

    if not explicit and not standalone and not structured_date:
        return "no_explicit_birthday"

    birthday = parse_birthday(text)

    if not birthday:
        return "birthday_not_recognized"

    row = db.execute(
        "SELECT birthday, lifecycle FROM crm_contacts WHERE id=?",
        (contact_id,),
    ).fetchone()

    if row is None:
        return "contact_not_found"

    if row[1] != "warm":
        return "contact_not_warm"

    existing = str(row[0] or "").strip()

    if existing:
        if existing == birthday:
            return "birthday_confirmed"
        return "birthday_conflict_review"

    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()

    result = db.execute(
        """
        UPDATE crm_contacts
        SET birthday=?, updated_at=?
        WHERE id=? AND (birthday IS NULL OR birthday='')
        """,
        (birthday, now, contact_id),
    )

    return "birthday_saved" if result.rowcount == 1 else "birthday_conflict_review"
