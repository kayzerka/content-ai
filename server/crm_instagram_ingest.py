"""Idempotent Instagram event ingestion into existing CRM tables."""

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from crm_lead_temperature import classify_lead, upgrade_lifecycle


def ingest_instagram_event(
    external_user_id,
    external_event_id,
    event_type,
    text="",
    username="",
    crm_path=None,
):
    user_id = str(external_user_id or "").strip()
    event_id = str(external_event_id or "").strip()
    username = str(username or "").strip().lstrip("@")
    if username.lower().startswith("instagram:") or username.isdigit():
        username = ""

    if not user_id or not event_id:
        return {"status": "skipped", "reason": "missing_identity_or_event"}

    path = Path(crm_path) if crm_path else (
        Path(__file__).resolve().parent / "data/crm_v1.sqlite"
    )

    detected = classify_lead(event_type, text)
    now = datetime.now(timezone.utc).isoformat()

    db = sqlite3.connect(str(path), timeout=30)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")

    try:
        db.execute("BEGIN IMMEDIATE")

        # A repeated event must not create another contact or change status.
        duplicate = db.execute("""
            SELECT contact_id
            FROM crm_events
            WHERE source='instagram_webhook'
              AND external_event_id=?
        """, (event_id,)).fetchone()

        if duplicate:
            db.rollback()
            return {
                "status": "duplicate",
                "contact_id": duplicate[0],
            }

        # Use the exact Meta user ID, not an inferred username.
        identity = db.execute("""
            SELECT contact_id
            FROM crm_identities
            WHERE platform='instagram'
              AND external_id=?
        """, (user_id,)).fetchone()

        if identity:
            contact_id = identity[0]
            created = False
            # Later webhook events can enrich an ID-only contact.
            # Preserve names already supplied by a real person.
            if username:
                previous = db.execute(
                    "SELECT display_name FROM crm_contacts WHERE id=?",
                    (contact_id,)
                ).fetchone()
                old_name = str(previous[0] or "").strip() if previous else ""
                if (not old_name or old_name.lower().startswith("instagram:")
                        or old_name.isdigit()):
                    db.execute("""
                        UPDATE crm_contacts
                        SET display_name=?, updated_at=?
                        WHERE id=?
                    """, (username, now, contact_id))
        else:
            contact_id = uuid.uuid4().hex
            created = True

            db.execute("""
                INSERT INTO crm_contacts
                (id, display_name, lifecycle, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                contact_id,
                username,
                detected,
                now,
                now,
            ))

            db.execute("""
                INSERT INTO crm_identities
                (platform, external_id, contact_id)
                VALUES ('instagram', ?, ?)
            """, (user_id, contact_id))

        current = db.execute("""
            SELECT lifecycle
            FROM crm_contacts
            WHERE id=?
        """, (contact_id,)).fetchone()[0]

        updated = upgrade_lifecycle(current, detected)

        if updated != current:
            db.execute("""
                UPDATE crm_contacts
                SET lifecycle=?, updated_at=?
                WHERE id=?
            """, (updated, now, contact_id))

        db.execute("""
            INSERT INTO crm_events
            (id, contact_id, source, event_type,
             external_event_id, occurred_at)
            VALUES (?, ?, 'instagram_webhook', ?, ?, ?)
        """, (
            uuid.uuid4().hex,
            contact_id,
            "instagram_inquiry" if detected == "warm"
            else "instagram_reaction",
            event_id,
            now,
        ))

        # Capture explicit customer intent from this accepted, non-duplicate event.
        if text:
            from crm_auto_context_capture_v1 import capture_inbound_context
            capture_inbound_context(
                db, contact_id=contact_id, text=text,
                source="instagram_webhook",
                evidence_ref=event_id,
            )

        db.commit()

        return {
            "status": "created" if created else "updated",
            "contact_id": contact_id,
            "lifecycle": updated,
        }

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
