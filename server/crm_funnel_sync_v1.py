#!/usr/bin/env python3
"""Read-only Instagram funnel -> CRM reconciliation audit."""

import argparse
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/content.db"
CRM = ROOT / "data/crm_v1.sqlite"

# Поки автоматичний допуск обмежений підтвердженими людьми.
CONFIRMED_USERS = {
    "lili_karpenko98",
    "milasidore",
}

TEST_NAMES = {
    "test_user",
    "test_user2",
    "front_test_user",
    "kw_test",
}


def readonly(path):
    if not path.is_file():
        raise FileNotFoundError(path)

    db = sqlite3.connect(
        f"file:{path.resolve()}?mode=ro",
        uri=True,
    )
    db.row_factory = sqlite3.Row
    return db


def audit():
    source = readonly(SOURCE)
    crm = readonly(CRM)

    try:
        rows = source.execute("""
            SELECT id, source_platform, source_table,
                   source_row_id, external_user_id,
                   username, created_at
            FROM funnel_leads
            ORDER BY id
        """).fetchall()

        stats = {
            "source_rows": len(rows),
            "confirmed": 0,
            "excluded": 0,
            "pending_review": 0,
            "existing_contacts": 0,
            "missing_contacts": 0,
            "existing_events": 0,
            "missing_events": 0,
            "conflicts": 0,
        }

        for row in rows:
            username = (row["username"] or "").strip().lower()

            if username in TEST_NAMES:
                stats["excluded"] += 1
                continue

            if (
                row["source_platform"] != "instagram"
                or username not in CONFIRMED_USERS
            ):
                stats["pending_review"] += 1
                continue

            stats["confirmed"] += 1

            identity = crm.execute("""
                SELECT contact_id
                FROM crm_identities
                WHERE platform='instagram'
                  AND LOWER(TRIM(external_id))=?
            """, (username,)).fetchall()

            if len(identity) > 1:
                stats["conflicts"] += 1
                continue

            if identity:
                stats["existing_contacts"] += 1
                contact_id = identity[0]["contact_id"]
            else:
                stats["missing_contacts"] += 1
                contact_id = None

            source_table = row["source_table"]
            source_row_id = row["source_row_id"]

            event_key = (
                f"instagram:funnel_leads:"
                f"{source_table}:{source_row_id}"
            )

            events = crm.execute("""
                SELECT contact_id
                FROM crm_events
                WHERE
                    (source='instagram_funnel'
                     AND external_event_id=?)
                    OR
                    (source='instagram'
                     AND external_event_id=?)
            """, (event_key, event_key)).fetchall()

            if events:
                if (
                    contact_id is None
                    or any(
                        event["contact_id"] != contact_id
                        for event in events
                    )
                ):
                    stats["conflicts"] += 1
                else:
                    stats["existing_events"] += 1
            else:
                stats["missing_events"] += 1

        print("=== CRM FUNNEL SYNC DRY RUN ===")

        for key, value in stats.items():
            print(f"{key.upper()}: {value}")

        print("CRM CONTACTS:", crm.execute(
            "SELECT COUNT(*) FROM crm_contacts"
        ).fetchone()[0])

        print("CRM EVENTS:", crm.execute(
            "SELECT COUNT(*) FROM crm_events"
        ).fetchone()[0])

        print("CRM INTEGRITY:", crm.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0])

        print("\nNO DATABASE CHANGES")

        return stats

    finally:
        source.close()
        crm.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dry-run",
        action="store_true",
        required=True,
    )
    parser.parse_args()

    audit()
