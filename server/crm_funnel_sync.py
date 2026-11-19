import fcntl
import os
#!/usr/bin/env python3
"""Guarded Instagram Graph API + funnel CRM synchronization."""

import argparse
import sqlite3
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/content.db"
CRM = ROOT / "data/crm_v1.sqlite"

EXCLUDED = {
    "test_user", "test_user2",
    "front_test_user", "kw_test",
}

def connect_ro(path):
    db = sqlite3.connect(
        f"file:{path.resolve()}?mode=ro", uri=True
    )
    db.row_factory = sqlite3.Row
    return db

def collect(source):
    rows = source.execute("""
        SELECT f.source_table, f.source_row_id,
               f.username, f.created_at,
               r.source AS reaction_source,
               r.username AS reaction_username,
               d.reaction_id,
               linked.source AS linked_source,
               linked.username AS linked_username
        FROM funnel_leads f
        LEFT JOIN ig_reactions r
          ON f.source_table='ig_reactions'
         AND f.source_row_id=r.id
        LEFT JOIN ig_ai_reply_drafts d
          ON f.source_table='ig_ai_reply_drafts'
         AND f.source_row_id=d.id
        LEFT JOIN ig_reactions linked
          ON linked.id=d.reaction_id
        WHERE f.source_platform='instagram'
        ORDER BY f.id
    """).fetchall()

    accepted = []
    excluded = 0
    review = 0

    for row in rows:
        username = (row["username"] or "").strip().lower()

        if username in EXCLUDED:
            excluded += 1
            continue

        if not username:
            review += 1
            continue

        if row["source_table"] == "ig_reactions":
            valid = (
                row["reaction_source"] == "graph_api_sync"
                and username ==
                (row["reaction_username"] or "").strip().lower()
            )
        elif row["source_table"] == "ig_ai_reply_drafts":
            valid = (
                row["reaction_id"] is not None
                and row["linked_source"] == "graph_api_sync"
                and username ==
                (row["linked_username"] or "").strip().lower()
            )
        else:
            valid = False

        if not valid:
            review += 1
            continue

        accepted.append(row)

    return accepted, excluded, review

def _sync_unlocked(apply=False):
    with connect_ro(SOURCE) as source:
        rows, excluded, review = collect(source)

    with connect_ro(CRM) as crm:
        existing = {
            (r["platform"], r["external_id"].strip().lower()):
            r["contact_id"]
            for r in crm.execute("""
                SELECT platform, external_id, contact_id
                FROM crm_identities
            """)
        }
        events = {
            (r["source"], r["external_event_id"])
            for r in crm.execute("""
                SELECT source, external_event_id
                FROM crm_events
            """)
        }

    print("=== CRM FUNNEL SYNC V6 ===")
    print("ACCEPTED:", len(rows))
    print("EXCLUDED:", excluded)
    print("REVIEW:", review)

    pending_contacts = set()
    pending_events = []

    for row in rows:
        username = row["username"].strip().lower()
        key = (
            f"instagram:funnel_leads:"
            f"{row['source_table']}:{row['source_row_id']}"
        )

        if ("instagram", username) not in existing:
            pending_contacts.add(username)

        if (
            ("instagram_funnel", key) not in events
            and ("instagram", key) not in events
        ):
            pending_events.append((username, row, key))

    print("NEW CONTACTS:", len(pending_contacts))
    print("NEW EVENTS:", len(pending_events))

    # Validate ownership even when there are no new records.
    with connect_ro(CRM) as check_db:
        for row in rows:
            username = (row["username"] or "").strip().lower()

            identities = check_db.execute("""
                SELECT DISTINCT contact_id
                FROM crm_identities
                WHERE platform='instagram'
                  AND LOWER(TRIM(external_id))=?
            """, (username,)).fetchall()

            if len(identities) > 1:
                raise RuntimeError(
                    f"IDENTITY_CONFLICT: {username}"
                )

            key = (
                f"instagram:funnel_leads:"
                f"{row['source_table']}:{row['source_row_id']}"
            )

            owners = check_db.execute("""
                SELECT DISTINCT contact_id
                FROM crm_events
                WHERE external_event_id=?
                  AND source IN ('instagram_funnel','instagram')
            """, (key,)).fetchall()

            if len(owners) > 1:
                raise RuntimeError(
                    f"EVENT_OWNER_CONFLICT: {key}"
                )

            if owners:
                if not identities:
                    raise RuntimeError(
                        f"EVENT_OWNER_CONFLICT: missing identity for {key}"
                    )
                if owners[0]["contact_id"] != identities[0]["contact_id"]:
                    raise RuntimeError(
                        f"EVENT_OWNER_CONFLICT: {key}"
                    )

    print("IDENTITY AND EVENT OWNERSHIP: PASS")

    if not apply:
        print("DRY RUN — NO CHANGES")
        return

    if not pending_contacts and not pending_events:
        print("NOOP: no new records; no backup required")
        return

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = CRM.with_name(
        f"crm_before_sync_v6_{stamp}_{uuid.uuid4().hex[:8]}.sqlite"
    )

    # SQLite online backup handles databases using WAL mode.
    src = sqlite3.connect(str(CRM))
    dst = sqlite3.connect(str(backup))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    print("BACKUP:", backup)

    db = sqlite3.connect(str(CRM), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")

    try:
        db.execute("BEGIN IMMEDIATE")

        # Revalidate identities and event ownership under the write lock.
        for row in rows:
            username = (row["username"] or "").strip().lower()
            identity_rows = db.execute("""
                SELECT DISTINCT contact_id
                FROM crm_identities
                WHERE platform='instagram'
                  AND LOWER(TRIM(external_id))=?
            """, (username,)).fetchall()

            if len(identity_rows) > 1:
                raise RuntimeError(
                    f"IDENTITY_CONFLICT: {username}"
                )

            event_key = (
                f"instagram:funnel_leads:"
                f"{row['source_table']}:{row['source_row_id']}"
            )

            event_rows = db.execute("""
                SELECT DISTINCT contact_id
                FROM crm_events
                WHERE external_event_id=?
                  AND source IN ('instagram_funnel', 'instagram')
            """, (event_key,)).fetchall()

            if len(event_rows) > 1:
                raise RuntimeError(
                    f"EVENT_OWNER_CONFLICT: {event_key}"
                )

            if event_rows:
                if not identity_rows:
                    raise RuntimeError(
                        f"EVENT_OWNER_CONFLICT: missing identity for {event_key}"
                    )
                if event_rows[0]["contact_id"] != identity_rows[0]["contact_id"]:
                    raise RuntimeError(
                        f"EVENT_OWNER_CONFLICT: {event_key}"
                    )

        # Rebuild the mutation plan under the SQLite write lock.
        locked_contacts = set()
        locked_events = []

        for source_row in rows:
            username = source_row["username"].strip().lower()
            event_key = (
                f"instagram:funnel_leads:"
                f"{source_row['source_table']}:{source_row['source_row_id']}"
            )

            identity = db.execute("""
                SELECT contact_id
                FROM crm_identities
                WHERE platform='instagram'
                  AND LOWER(TRIM(external_id))=?
            """, (username,)).fetchone()

            if identity:
                existing[("instagram", username)] = identity["contact_id"]
            else:
                locked_contacts.add(username)

            event = db.execute("""
                SELECT 1
                FROM crm_events
                WHERE external_event_id=?
                  AND source IN ('instagram_funnel','instagram')
            """, (event_key,)).fetchone()

            if not event:
                locked_events.append((username, source_row, event_key))

        pending_contacts = locked_contacts
        pending_events = locked_events

        print("LOCKED PLAN CONTACTS:", len(pending_contacts))
        print("LOCKED PLAN EVENTS:", len(pending_events))

        for username in sorted(pending_contacts):
            row = db.execute("""
                SELECT contact_id FROM crm_identities
                WHERE platform='instagram'
                  AND LOWER(TRIM(external_id))=?
            """, (username,)).fetchone()

            if row:
                existing[("instagram", username)] = row["contact_id"]
                continue

            contact_id = uuid.uuid4().hex
            now = datetime.now(timezone.utc).isoformat()

            db.execute("""
                INSERT INTO crm_contacts
                (id, display_name, lifecycle, created_at, updated_at)
                VALUES (?, ?, 'cold', ?, ?)
            """, (contact_id, username, now, now))

            db.execute("""
                INSERT INTO crm_identities
                (platform, external_id, contact_id)
                VALUES ('instagram', ?, ?)
            """, (username, contact_id))

            existing[("instagram", username)] = contact_id

        for username, row, key in pending_events:
            contact_id = existing[("instagram", username)]
            event_type = (
                "instagram_reaction"
                if row["source_table"] == "ig_reactions"
                else "instagram_reply_draft"
            )

            exists = db.execute("""
                SELECT 1 FROM crm_events
                WHERE external_event_id=?
                  AND source IN ('instagram_funnel','instagram')
            """, (key,)).fetchone()

            if exists:
                continue

            db.execute("""
                INSERT INTO crm_events
                (id, contact_id, source, event_type,
                 external_event_id, occurred_at)
                VALUES (?, ?, 'instagram_funnel', ?, ?, ?)
            """, (
                uuid.uuid4().hex,
                contact_id,
                event_type,
                key,
                row["created_at"]
                or datetime.now(timezone.utc).isoformat()
            ))

        db.commit()

        print("SYNC COMMITTED")
        print("INTEGRITY:", db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0])

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()



def sync(apply=False):
    lock_path = CRM.with_name("crm_funnel_sync.lock")

    fd = os.open(
        str(lock_path),
        os.O_CREAT | os.O_RDWR,
        0o600
    )

    try:
        print("WAITING FOR CRM SYNC LOCK")

        fcntl.flock(fd, fcntl.LOCK_EX)

        print("CRM SYNC LOCK: ACQUIRED")

        try:
            return _sync_unlocked(apply=apply)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            print("CRM SYNC LOCK: RELEASED")

    finally:
        os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--sync", action="store_true")
    parser.add_argument("--confirm", default="")
    args = parser.parse_args()

    if args.sync and args.confirm != "APPLY":
        parser.error("--sync requires --confirm APPLY")

    sync(apply=args.sync)
