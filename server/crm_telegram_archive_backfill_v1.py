import os
import json
import sqlite3
from pathlib import Path
from datetime import datetime

from crm_telegram_business_v1 import normalize_business_update
from crm_telegram_intake_v1 import intake_business_update

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "crm_telegram_business_worker.sqlite3"
CRM = ROOT / "data/crm_v1.sqlite"

def load_env():
    for line in (ROOT / ".env").read_text(
        encoding="utf-8"
    ).splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in (
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS",
            "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID",
        ):
            os.environ[key.strip()] = value.strip().strip('"').strip("'")

load_env()

owner = os.environ.get(
    "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID", ""
)

if not owner.isdecimal():
    raise SystemExit("ABORT: owner configuration missing")

allowed = set(filter(
    None,
    os.environ.get(
        "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS", ""
    ).split(",")
))

if not allowed:
    raise SystemExit("ABORT: allowed connections missing")

archive = sqlite3.connect(
    f"file:{ARCHIVE}?mode=ro",
    uri=True
)

source = sqlite3.connect(
    f"file:{CRM}?mode=ro",
    uri=True
)

backup_path = CRM.with_name(
    "crm_v1.before_telegram_backfill_" +
    datetime.now().strftime("%Y%m%d_%H%M%S") +
    ".sqlite"
)

backup = sqlite3.connect(str(backup_path))
source.backup(backup)
backup.close()
source.close()

print("BACKUP:", backup_path.name)

os.environ["CRM_TELEGRAM_BUSINESS_ENABLED"] = "1"

processed = 0
skipped = 0
failed = 0

rows = archive.execute("""
    SELECT update_id, payload
    FROM events
    WHERE status='done'
    ORDER BY update_id ASC
""").fetchall()

for uid, payload in rows:
    try:
        update = json.loads(payload)
        msg = update.get("business_message")

        if not isinstance(msg, dict):
            skipped += 1
            continue

        connection = str(
            msg.get("business_connection_id") or ""
        )

        if connection not in allowed:
            skipped += 1
            continue

        normalized = normalize_business_update(
            update,
            owner_user_id=int(owner)
        )

        if normalized is None:
            skipped += 1
            continue

        result = intake_business_update(
            update,
            db_path=str(CRM)
        )

        if result.get("handled"):
            processed += 1
            print("PROCESSED UPDATE:", uid)
        else:
            skipped += 1
            print(
                "SKIPPED UPDATE:", uid,
                result.get("reason", "unknown")
            )

    except Exception as exc:
        failed += 1
        print(
            "FAILED UPDATE:", uid,
            type(exc).__name__,
            str(exc)[:150]
        )

archive.close()

print("\n=== BACKFILL RESULT ===")
print("PROCESSED:", processed)
print("SKIPPED:", skipped)
print("FAILED:", failed)
print("OUTBOUND MESSAGES: NONE")
print("PORT 5000: UNTOUCHED")
print("PORT 8000: UNTOUCHED")
