"""Read-only CRM birthday registry API for existing Birthday Bot."""

import sqlite3
from datetime import date
from pathlib import Path



ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "db/telegram.sqlite"



def get_db():
    db = sqlite3.connect(
        f"file:{DB_PATH.resolve()}?mode=ro",
        uri=True
    )
    db.row_factory = sqlite3.Row
    return db

def next_birthday(value):
    if not value:
        return None

    try:
        month, day = map(int, str(value)[-5:].split("-"))
        today = date.today()

        for year in (today.year, today.year + 1,
                     today.year + 2, today.year + 3):
            try:
                candidate = date(year, month, day)
            except ValueError:
                continue

            if candidate >= today:
                return (candidate - today).days

    except (ValueError, TypeError):
        pass

    return None


def birthday_crm_contacts(
    lifecycle: str = "all",
    with_birthday: bool = False,
):
    db = get_db()

    try:
        rows = db.execute("""
            SELECT
                crm_contact_id,
                display_name,
                lifecycle,
                birthday,
                platform,
                external_id
            FROM crm_birthday_registry_v1
            ORDER BY display_name COLLATE NOCASE
        """).fetchall()
    finally:
        db.close()

    items = []

    for row in rows:
        item = dict(row)

        if lifecycle != "all" and item["lifecycle"] != lifecycle:
            continue

        if with_birthday and not item["birthday"]:
            continue

        item["days_until_birthday"] = next_birthday(
            item["birthday"]
        )

        items.append(item)

    return {
        "ok": True,
        "total": len(items),
        "contacts": items,
        "outbound_messages": 0
    }


def upcoming_birthdays(days: int = 30):
    result = birthday_crm_contacts(with_birthday=True)

    contacts = [
        item for item in result["contacts"]
        if item["days_until_birthday"] is not None
        and item["days_until_birthday"] <= days
    ]

    contacts.sort(key=lambda x: x["days_until_birthday"])

    return {
        "ok": True,
        "days": days,
        "total": len(contacts),
        "contacts": contacts,
        "outbound_messages": 0
    }
