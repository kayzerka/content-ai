"""Birthday capture for professional CRM conversations.

Outgoing request -> pending state -> incoming answer -> CRM birthday.
All operations run inside the caller's SQLite transaction.
"""

import re
from datetime import date, datetime, timedelta, timezone

REQUEST = re.compile(
    r"(?:"
    r"(?:потрібн|необхідн|напиш|вкаж|надішл|скаж|"
    r"нужн|необходим|напиш|укаж|пришл|сообщ|"
    r"need|provide|send|tell|benötig|brauch|bitte)"
    r"[\s\S]{0,100}"
    r"(?:дат[ауи] народжен|дат[ауи] рожден|"
    r"день народжен|день рожден|date of birth|"
    r"birth date|geburtsdatum)"
    r"|"
    r"(?:дат[ауи] народжен|дат[ауи] рожден|"
    r"date of birth|geburtsdatum)"
    r"[\s\S]{0,100}"
    r"(?:потрібн|необхідн|нужн|напиш|"
    r"вкаж|надішл|need|provide|send|benötig)"
    r")",
    re.IGNORECASE,
)

NUMERIC = re.compile(
    r"(?<!\d)(\d{1,2})[./-](\d{1,2})"
    r"(?:[./-](\d{4}))?(?!\d)"
)

MONTHS = {
    "січня": 1, "января": 1,
    "лютого": 2, "февраля": 2,
    "березня": 3, "марта": 3,
    "квітня": 4, "апреля": 4,
    "травня": 5, "мая": 5,
    "червня": 6, "июня": 6,
    "липня": 7, "июля": 7,
    "серпня": 8, "августа": 8,
    "вересня": 9, "сентября": 9,
    "жовтня": 10, "октября": 10,
    "листопада": 11, "ноября": 11,
    "грудня": 12, "декабря": 12,
}

WORDS = re.compile(
    r"(?<!\d)(\d{1,2})\s+("
    + "|".join(map(re.escape, MONTHS))
    + r")(?:\s+(\d{4}))?(?!\d)",
    re.IGNORECASE,
)

OTHER_PERSON = re.compile(
    r"\b(?:дитин\w*|дочк\w*|доньк\w*|"
    r"син\w*|сын\w*|мам\w*|тат\w*|"
    r"чоловік\w*|муж\w*|подруг\w*|"
    r"клієнт\w*|клиент\w*|"
    r"mother|father|daughter|son|wife|husband)\b",
    re.IGNORECASE,
)


def init_schema(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS crm_birthday_wait_v1 (
            platform TEXT NOT NULL,
            chat_id TEXT NOT NULL,
            contact_id TEXT NOT NULL,
            trigger_message_id TEXT NOT NULL,
            requested_at TEXT NOT NULL,
            status TEXT NOT NULL,
            completed_at TEXT,
            PRIMARY KEY(platform, chat_id, contact_id)
        )
    """)


def parse_birthday(text):
    if not isinstance(text, str) or len(text) > 1000:
        return None

    if OTHER_PERSON.search(text):
        return None

    found = []

    # Remove birth-time notation before date extraction.
    # Otherwise 20.20 can be mistaken for a second date.
    clean_text = re.sub(
        r"\b(?:в|о|at|um)\s*\d{1,2}[.:]\d{2}\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )

    for m in NUMERIC.finditer(clean_text):
        found.append((int(m[1]), int(m[2]),
                      int(m[3]) if m[3] else None))

    for m in WORDS.finditer(clean_text):
        found.append((int(m[1]), MONTHS[m[2].lower()],
                      int(m[3]) if m[3] else None))

    if len(found) != 1:
        return None

    day, month, year = found[0]

    try:
        date(year or 2000, month, day)
    except ValueError:
        return None

    today = datetime.now(timezone.utc).date()

    if year is not None:
        if year < today.year - 120:
            return None
        if date(year, month, day) > today:
            return None
        return f"{year:04d}-{month:02d}-{day:02d}"

    return f"--{month:02d}-{day:02d}"


def process_message(
    db, *, platform, chat_id, message_id,
    contact_id, direction, text
):
    init_schema(db)

    key = (str(platform), str(chat_id), str(contact_id))
    now = datetime.now(timezone.utc)
    now_text = now.isoformat()

    if direction == "outgoing":
        if not REQUEST.search(str(text or "")):
            return "no_trigger"

        db.execute("""
            INSERT INTO crm_birthday_wait_v1
            (platform, chat_id, contact_id,
             trigger_message_id, requested_at, status)
            VALUES (?, ?, ?, ?, ?, 'waiting')
            ON CONFLICT(platform, chat_id, contact_id)
            DO UPDATE SET
                trigger_message_id=excluded.trigger_message_id,
                requested_at=excluded.requested_at,
                status='waiting',
                completed_at=NULL
        """, (*key, str(message_id), now_text))

        return "waiting_for_birthday"

    if direction != "incoming":
        return "ignored"

    pending = db.execute("""
        SELECT requested_at
        FROM crm_birthday_wait_v1
        WHERE platform=? AND chat_id=? AND contact_id=?
          AND status='waiting'
    """, key).fetchone()

    if not pending:
        return "no_pending_request"

    try:
        requested = datetime.fromisoformat(pending[0])
        if requested.tzinfo is None:
            requested = requested.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return "invalid_pending_timestamp"

    if now - requested > timedelta(days=30):
        db.execute("""
            UPDATE crm_birthday_wait_v1
            SET status='expired', completed_at=?
            WHERE platform=? AND chat_id=? AND contact_id=?
        """, (now_text, *key))
        return "request_expired"

    birthday = parse_birthday(text)

    if not birthday:
        return "waiting_for_valid_date"

    existing = db.execute("""
        SELECT birthday, lifecycle FROM crm_contacts WHERE id=?
    """, (contact_id,)).fetchone()

    if not existing:
        return "contact_not_found"

    if existing[1] != "warm":
        return "contact_not_warm"

    old = str(existing[0] or "").strip()

    if old and old != birthday:
        db.execute("""
            UPDATE crm_birthday_wait_v1
            SET status='conflict', completed_at=?
            WHERE platform=? AND chat_id=? AND contact_id=?
        """, (now_text, *key))
        return "birthday_conflict_review"

    if not old:
        db.execute("""
            UPDATE crm_contacts
            SET birthday=?, updated_at=?
            WHERE id=? AND (birthday IS NULL OR birthday='')
        """, (birthday, now_text, contact_id))

    db.execute("""
        UPDATE crm_birthday_wait_v1
        SET status='completed', completed_at=?
        WHERE platform=? AND chat_id=? AND contact_id=?
    """, (now_text, *key))

    return "birthday_saved" if not old else "birthday_confirmed"


# CRM_BIRTHDAY_FACEBOOK_V1

SUPPORTED_BIRTHDAY_PLATFORMS = (
    "instagram",
    "telegram",
    "facebook",
)

BIRTHDAY_PLATFORM_CONNECTIONS = {
    "instagram": "EXISTING_INTEGRATION",
    "telegram": "EXISTING_INTEGRATION",
    "facebook": "NOT_CONNECTED",
}


def birthday_platform_status():
    """Describe platform readiness without making network calls."""
    return dict(BIRTHDAY_PLATFORM_CONNECTIONS)
