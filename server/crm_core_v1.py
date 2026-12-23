"""CRM foundation: identity-aware leads and verified purchase promotion.

No network access, no background jobs, no production database mutation on import.
Only trusted payment adapters or an authorized operator may call confirm_payment.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def _now():
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS crm_contacts (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL DEFAULT '',
            lifecycle TEXT NOT NULL DEFAULT 'cold'
                CHECK(lifecycle IN ('cold','warm')),
            birthday TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            CHECK(lifecycle = 'warm' OR birthday IS NULL)
        );
        CREATE TABLE IF NOT EXISTS crm_identities (
            platform TEXT NOT NULL,
            external_id TEXT NOT NULL,
            contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
            PRIMARY KEY(platform,external_id)
        );
        CREATE TABLE IF NOT EXISTS crm_events (
            id TEXT PRIMARY KEY,
            contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
            source TEXT NOT NULL,
            event_type TEXT NOT NULL,
            external_event_id TEXT,
            occurred_at TEXT NOT NULL,
            UNIQUE(source,external_event_id)
        );
        CREATE TABLE IF NOT EXISTS crm_orders (
            id TEXT PRIMARY KEY,
            contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
            description TEXT NOT NULL,
            amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
            currency TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS crm_payments (
            id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL REFERENCES crm_orders(id),
            provider TEXT NOT NULL,
            provider_payment_id TEXT NOT NULL,
            amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
            currency TEXT NOT NULL,
            confirmed_at TEXT NOT NULL,
            UNIQUE(provider,provider_payment_id)
        );
        CREATE TABLE IF NOT EXISTS crm_status_history (
            id TEXT PRIMARY KEY,
            contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
            old_status TEXT NOT NULL,
            new_status TEXT NOT NULL,
            reason TEXT NOT NULL,
            changed_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS crm_events_contact_idx
            ON crm_events(contact_id,occurred_at);
        CREATE INDEX IF NOT EXISTS crm_orders_contact_idx
            ON crm_orders(contact_id);
    """)
    # crm-contact-delete-v1: block explicitly excluded external identities.
    db.execute("""CREATE TABLE IF NOT EXISTS crm_deleted_identity_blocks (
        platform TEXT NOT NULL, external_id TEXT NOT NULL,
        PRIMARY KEY(platform, external_id))""")
    return db


def ingest_lead(db, *, platform: str, external_id: str, event_id: str,
                display_name: str = '', event_type: str = 'inquiry') -> str:
    """Idempotent intake; never merges identities based on name alone."""
    if not platform or not external_id or not event_id:
        raise ValueError("platform, external_id and event_id are required")
    # crm-contact-delete-v1: never recreate a manually removed identity.
    if db.execute("SELECT 1 FROM crm_deleted_identity_blocks WHERE platform=? AND external_id=?", (platform, external_id)).fetchone():
        raise ValueError("contact_identity_excluded")
    with db:
        row = db.execute(
            "SELECT contact_id FROM crm_identities WHERE platform=? AND external_id=?",
            (platform, external_id)).fetchone()
        if row:
            contact_id = row["contact_id"]
            # A later event may supply the real name after an ID-only import.
            # Never overwrite a real name with a platform identifier or blank.
            candidate = (display_name or "").strip()
            if candidate and not candidate.lower().startswith(
                ("instagram:", "telegram:", "telegram_bot:", "telegram_business:")
            ) and not candidate.isdigit():
                current = db.execute(
                    "SELECT display_name FROM crm_contacts WHERE id=?", (contact_id,)
                ).fetchone()
                previous = (current["display_name"] or "").strip() if current else ""
                if not previous or previous.lower().startswith(
                    ("instagram:", "telegram:", "telegram_bot:", "telegram_business:")
                ) or previous.isdigit():
                    db.execute(
                        "UPDATE crm_contacts SET display_name=?,updated_at=? WHERE id=?",
                        (candidate, _now(), contact_id))
        else:
            contact_id = uuid4().hex
            now = _now()
            db.execute(
                "INSERT INTO crm_contacts(id,display_name,created_at,updated_at) VALUES(?,?,?,?)",
                (contact_id, display_name, now, now))
            db.execute(
                "INSERT INTO crm_identities(platform,external_id,contact_id) VALUES(?,?,?)",
                (platform, external_id, contact_id))
        db.execute(
            "INSERT OR IGNORE INTO crm_events(id,contact_id,source,event_type,external_event_id,occurred_at) VALUES(?,?,?,?,?,?)",
            (uuid4().hex, contact_id, platform, event_type, event_id, _now()))
    return contact_id


def create_order(db, *, contact_id: str, description: str,
                 amount_minor: int, currency: str) -> str:
    if amount_minor <= 0 or not currency:
        raise ValueError("valid amount and currency required")
    order_id = uuid4().hex
    from crm_course_delivery_v1 import delivery_transaction
    with delivery_transaction(db):
        db.execute(
            "INSERT INTO crm_orders(id,contact_id,description,amount_minor,currency,created_at) VALUES(?,?,?,?,?,?)",
            (order_id, contact_id, description, amount_minor, currency, _now()))
    return order_id


def confirm_payment(db, *, order_id: str, provider: str,
                    provider_payment_id: str, amount_minor: int,
                    currency: str, verified: bool = False) -> bool:
    """Call ONLY after signature/API verification or authorized manual approval.

    Returns True for a new payment, False for an exact duplicate.
    Conflicting reuse of a provider payment ID fails closed.
    """
    if not verified:
        raise PermissionError("Payment verification required")
    if not provider or not provider_payment_id or amount_minor <= 0:
        raise ValueError("invalid payment evidence")
    with db:
        order = db.execute("SELECT * FROM crm_orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise ValueError("unknown order")
        if order["currency"] != currency:
            raise ValueError("currency mismatch")
        existing = db.execute(
            "SELECT * FROM crm_payments WHERE provider=? AND provider_payment_id=?",
            (provider, provider_payment_id)).fetchone()
        if existing:
            if (existing["order_id"], existing["amount_minor"], existing["currency"]) != (
                order_id, amount_minor, currency
            ):
                raise ValueError("conflicting payment identifier")
            return False
        db.execute(
            "INSERT INTO crm_payments(id,order_id,provider,provider_payment_id,amount_minor,currency,confirmed_at) VALUES(?,?,?,?,?,?,?)",
            (uuid4().hex, order_id, provider, provider_payment_id, amount_minor, currency, _now()))
        contact = db.execute("SELECT lifecycle FROM crm_contacts WHERE id=?", (order["contact_id"],)).fetchone()
        if contact["lifecycle"] == "cold":
            db.execute(
                "UPDATE crm_contacts SET lifecycle='warm',updated_at=? WHERE id=?",
                (_now(), order["contact_id"]))
            db.execute(
                "INSERT INTO crm_status_history(id,contact_id,old_status,new_status,reason,changed_at) VALUES(?,?,?,?,?,?)",
                (uuid4().hex, order["contact_id"], "cold", "warm",
                 "first_verified_payment:" + order_id, _now()))
        from crm_course_enrollment_v1 import reconcile_order
        reconcile_order(db, order_id)
    return True


def list_contacts(db, lifecycle: str):
    if lifecycle not in ("cold", "warm"):
        raise ValueError("unknown lifecycle")
    contacts = [dict(row) for row in db.execute(
        "SELECT * FROM crm_contacts WHERE lifecycle=? ORDER BY updated_at DESC",
        (lifecycle,)).fetchall()]
    # Return only channel types, not raw platform IDs or send permissions.
    # The bot must use the identity table and channel-specific authorization
    # when preparing any interaction; no platform implies consent.
    identity_rows = db.execute("""
        SELECT i.contact_id, i.platform
        FROM crm_identities i
        JOIN crm_contacts c ON c.id=i.contact_id
        WHERE c.lifecycle=?
        ORDER BY i.contact_id, i.platform
    """, (lifecycle,)).fetchall()
    channels = {}
    for identity in identity_rows:
        platform = str(identity["platform"]).lower()
        channel = ("instagram" if platform.startswith("instagram")
                   else "telegram" if platform.startswith("telegram")
                   else platform)
        bucket = channels.setdefault(identity["contact_id"], [])
        if channel not in bucket:
            bucket.append(channel)
    for contact in contacts:
        contact["platforms"] = channels.get(contact["id"], [])
        contact["preferred_platform"] = (
            contact["platforms"][0] if len(contact["platforms"]) == 1 else None
        )
        contact["outbound_authorized"] = False
    return contacts


def set_warm_birthday(db, contact_id: str, birthday: str):
    """Birthday collection restricted to warm customers; no outbound messages."""
    datetime.strptime(birthday, "%Y-%m-%d")
    with db:
        cur = db.execute(
            "UPDATE crm_contacts SET birthday=?,updated_at=? WHERE id=? AND lifecycle='warm'",
            (birthday, _now(), contact_id))
        if cur.rowcount != 1:
            raise ValueError("birthday requires an existing warm customer")
