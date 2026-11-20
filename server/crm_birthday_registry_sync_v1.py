"""Safe CRM -> Birthday Bot registry synchronization. No messaging."""

import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CRM_PATH = ROOT / "data/crm_v1.sqlite"
BIRTHDAY_PATH = ROOT / "db/telegram.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS crm_birthday_registry_v1 (
    crm_contact_id TEXT PRIMARY KEY,
    display_name TEXT,
    lifecycle TEXT,
    birthday TEXT,
    platform TEXT,
    external_id TEXT,
    synced_at TEXT NOT NULL
);
"""

def sync_registry(crm_path=CRM_PATH, birthday_path=BIRTHDAY_PATH):
    crm = sqlite3.connect(
        f"file:{Path(crm_path).resolve()}?mode=ro",
        uri=True
    )
    birthday = sqlite3.connect(
        str(birthday_path),
        timeout=15,
    )
    birthday.execute("PRAGMA busy_timeout = 15000")

    now = datetime.now(timezone.utc).isoformat()

    try:
        rows = crm.execute("""
            SELECT
                c.id,
                c.display_name,
                c.lifecycle,
                c.birthday,
                i.platform,
                i.external_id
            FROM crm_contacts c
            LEFT JOIN crm_identities i
              ON i.contact_id = c.id
            ORDER BY c.id, i.platform, i.external_id
        """).fetchall()

        contacts = {}

        for cid, name, lifecycle, dob, platform, external in rows:
            if cid not in contacts:
                contacts[cid] = (
                    cid,
                    name,
                    lifecycle,
                    dob,
                    platform,
                    external,
                    now
                )
            elif platform and str(platform).startswith("telegram_business:"):
                contacts[cid] = (
                    cid,
                    name,
                    lifecycle,
                    dob,
                    platform,
                    external,
                    now
                )

        with birthday:
            birthday.execute(SCHEMA)

            for item in contacts.values():
                birthday.execute("""
                    INSERT INTO crm_birthday_registry_v1
                    (
                        crm_contact_id,
                        display_name,
                        lifecycle,
                        birthday,
                        platform,
                        external_id,
                        synced_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(crm_contact_id)
                    DO UPDATE SET
                        display_name=excluded.display_name,
                        lifecycle=excluded.lifecycle,
                        birthday=excluded.birthday,
                        platform=excluded.platform,
                        external_id=excluded.external_id,
                        synced_at=excluded.synced_at
                """, item)

        count = birthday.execute("""
            SELECT COUNT(*)
            FROM crm_birthday_registry_v1
        """).fetchone()[0]

        return {
            "ok": True,
            "crm_contacts": len(contacts),
            "birthday_registry": count,
            "outbound_messages": 0
        }

    finally:
        crm.close()
        birthday.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--crm", default=str(CRM_PATH))
    parser.add_argument("--birthday", default=str(BIRTHDAY_PATH))
    args = parser.parse_args()

    print(sync_registry(args.crm, args.birthday))
