"""CRM V2: allowlisted message intake and product interest classification.

No network operations. No outbound messaging.
"""
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data/crm_v1.sqlite"

PRODUCTS = {
    "quantum_regression": (
        "Квантова регресія",
        ("регресія", "регрессию", "регрессия", "regression"),
    ),
    "bv": (
        "БВ — практика",
        ("бв", "божественне вирівнювання", "божественное выравнивание"),
    ),
    "bv_training": (
        "Навчання БВ",
        ("навчання бв", "обучение бв", "курс бв", "інструктор бв"),
    ),
    "karmic_management": (
        "Кармічний менеджмент",
        ("кармічний менеджмент", "кармический менеджмент", "майкл роуч"),
    ),
    "nkr_training": (
        "Навчання НКР",
        ("нкр", "курс нкр", "навчання нкр"),
    ),
}

HOT_WORDS = (
    "хочу записатися", "хочу записаться",
    "як оплатити", "как оплатить",
    "готова оплатити", "готов оплатить",
    "бронюю", "забронювати",
)

WARM_WORDS = (
    "скільки коштує", "сколько стоит",
    "ціна", "цена", "вартість",
    "розкажіть", "расскажите",
    "цікавить", "интересует",
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "").lower()).strip()


def matches_phrase(text, phrase):
    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return re.search(pattern, text, re.UNICODE) is not None


def classify_interests(text):
    normalized = normalize_text(text)
    results = []

    for product_id, (_, phrases) in PRODUCTS.items():
        if not any(matches_phrase(normalized, p) for p in phrases):
            continue

        temperature = "cold"

        if any(p in normalized for p in HOT_WORDS):
            temperature = "hot"
        elif any(p in normalized for p in WARM_WORDS):
            temperature = "warm"

        results.append((product_id, temperature))

    return results


def seed_products(db):
    """Add missing catalog entries without modifying existing products."""
    now = utc_now()

    for product_id, (name, _) in PRODUCTS.items():
        db.execute(
            """
            INSERT OR IGNORE INTO crm_products
            (id, name, description, audience, tags_json,
             url, price_minor, currency, active, created_at)
            VALUES (?, ?, '', '', '[]', '', NULL, 'EUR', 1, ?)
            """,
            (product_id, name, now),
        )


def allow_chat(db, platform, chat_id, approved_by):
    """Explicitly authorize one professional chat."""
    if not approved_by or not str(approved_by).strip():
        raise ValueError("approved_by is required")

    if platform not in ("telegram", "instagram", "facebook"):
        raise ValueError("unsupported platform")

    chat_id = str(chat_id).strip()
    if not chat_id:
        raise ValueError("chat_id is required")

    db.execute(
        """
        INSERT INTO crm_v2_chat_scope
        (platform, chat_id, scope, approved_by, approved_at)
        VALUES (?, ?, 'professional', ?, ?)
        ON CONFLICT(platform, chat_id) DO UPDATE SET
            scope='professional',
            approved_by=excluded.approved_by,
            approved_at=excluded.approved_at
        """,
        (platform, chat_id, approved_by, utc_now()),
    )


def ingest_message(
    db,
    *,
    platform,
    chat_id,
    message_id,
    contact_id,
    direction,
    text,
    occurred_at=None,
):
    """Store only explicitly allowlisted professional messages."""
    if platform not in ("telegram", "instagram"):
        return {"status": "skipped", "reason": "unsupported_platform"}

    chat_id = str(chat_id or "").strip()
    message_id = str(message_id or "").strip()

    if not chat_id or not message_id:
        return {"status": "skipped", "reason": "missing_identity"}

    if direction not in ("incoming", "outgoing"):
        return {"status": "skipped", "reason": "invalid_direction"}

    scope = db.execute(
        """
        SELECT scope FROM crm_v2_chat_scope
        WHERE platform=? AND chat_id=?
        """,
        (platform, chat_id),
    ).fetchone()

    if not scope or scope[0] != "professional":
        return {"status": "skipped", "reason": "chat_not_allowed"}

    if not contact_id or not db.execute(
        "SELECT 1 FROM crm_contacts WHERE id=?",
        (contact_id,),
    ).fetchone():
        return {"status": "skipped", "reason": "unknown_contact"}

    existing = db.execute(
        """
        SELECT 1 FROM crm_v2_messages
        WHERE platform=? AND chat_id=? AND message_id=?
        """,
        (platform, chat_id, message_id),
    ).fetchone()

    if existing:
        return {"status": "duplicate"}

    text = str(text or "")
    interests = classify_interests(text) if direction == "incoming" else []

    db.execute(
        """
        INSERT INTO crm_v2_messages
        (platform, chat_id, message_id, contact_id, direction,
         message_text, occurred_at, classification)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            platform,
            chat_id,
            message_id,
            contact_id,
            direction,
            text,
            occurred_at or utc_now(),
            "product_interest" if interests else "unclassified",
        ),
    )

    priority = {
        "unknown": 0,
        "cold": 1,
        "warm": 2,
        "hot": 3,
        "customer": 4,
    }

    for product_id, temperature in interests:
        old = db.execute(
            """
            SELECT temperature
            FROM crm_v2_product_interests
            WHERE contact_id=? AND product_id=?
            """,
            (contact_id, product_id),
        ).fetchone()

        if old and priority.get(old[0], 0) >= priority[temperature]:
            continue

        db.execute(
            """
            INSERT INTO crm_v2_product_interests
            (contact_id, product_id, temperature,
             confidence, evidence_ref, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(contact_id, product_id) DO UPDATE SET
                temperature=excluded.temperature,
                confidence=excluded.confidence,
                evidence_ref=excluded.evidence_ref,
                updated_at=excluded.updated_at
            """,
            (
                contact_id,
                product_id,
                temperature,
                0.5,
                f"{platform}:{chat_id}:{message_id}",
                utc_now(),
            ),
        )

    # CRM_BIRTHDAY_CAPTURE_V1_INTEGRATION
    from crm_birthday_capture_v1 import process_message
    process_message(
        db,
        platform=platform,
        chat_id=chat_id,
        message_id=message_id,
        contact_id=contact_id,
        direction=direction,
        text=text,
    )
    return {
        "status": "created",
        "interests": interests,
    }
