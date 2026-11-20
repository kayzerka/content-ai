"""Read-only Birthday -> CRM Telegram Outbox planner.

No drafts, approvals, database writes or outbound messages.
"""

import sqlite3
from pathlib import Path

from crm_birthday_registry_api_v1 import upcoming_birthdays

ROOT = Path(__file__).resolve().parent
CRM_DB = ROOT / "data/crm_v1.sqlite"


def plan_birthdays(days=30, crm_path=CRM_DB):
    days = int(days)

    if not 0 <= days <= 366:
        raise ValueError("days must be between 0 and 366")

    result = upcoming_birthdays(days=days)

    db_path = Path(crm_path).resolve()
    db = sqlite3.connect(
        db_path.as_uri() + "?mode=ro",
        uri=True,
        timeout=5,
    )
    db.row_factory = sqlite3.Row

    items = []

    try:
        binding_table = db.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type='table'
              AND name='crm_telegram_bindings'
            """
        ).fetchone()

        for contact in result["contacts"]:
            contact_id = contact["crm_contact_id"]

            existing = db.execute(
                """
                SELECT id, status
                FROM crm_telegram_outbox
                WHERE contact_id=?
                  AND status IN (
                    'draft','approved','sending',
                    'sent','unknown'
                  )
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (contact_id,),
            ).fetchone()

            items.append({
                "contact_id": contact_id,
                "display_name": contact["display_name"],
                "birthday": contact["birthday"],
                "days_until_birthday": (
                    contact["days_until_birthday"]
                ),
                "platform": contact["platform"],
                "has_existing_outbox_item": bool(existing),
                "existing_outbox_status": (
                    existing["status"] if existing else None
                ),
                "binding_schema_present": bool(binding_table),
                "action": (
                    "review_existing"
                    if existing
                    else "verify_binding_before_draft"
                ),
            })
    finally:
        db.close()

    return {
        "ok": True,
        "days": days,
        "total": len(items),
        "contacts": items,
        "drafts_created": 0,
        "outbound_messages": 0,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(
        plan_birthdays(),
        ensure_ascii=False,
        indent=2,
    ))
