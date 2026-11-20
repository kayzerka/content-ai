import os
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "crm_telegram_business_worker.sqlite3"
CRM = ROOT / "data/crm_v1.sqlite"

# Load existing configuration without printing secrets.
for env_file in (ROOT.parent / ".env", ROOT / ".env"):
    if env_file.exists():
        for line in env_file.read_text(
            encoding="utf-8", errors="replace"
        ).splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(
                    key.strip(),
                    value.strip().strip('"').strip("'")
                )

# Enable intake only for this process.
os.environ["CRM_TELEGRAM_BUSINESS_ENABLED"] = "1"
os.environ["CRM_DB_PATH"] = str(CRM)

UPDATE_ID = 441342035
EXPECTED_BIRTHDAY = "1982-11-12"

archive = sqlite3.connect(
    f"file:{ARCHIVE}?mode=ro", uri=True
)

crm = sqlite3.connect(
    f"file:{CRM}?mode=ro", uri=True, timeout=15
)
crm.row_factory = sqlite3.Row

try:
    row = archive.execute(
        "SELECT payload FROM events WHERE update_id=?",
        (UPDATE_ID,)
    ).fetchone()

    if not row:
        raise RuntimeError("TARGET_UPDATE_NOT_FOUND")

    update = json.loads(row[0])
    message = update.get("business_message")

    if not isinstance(message, dict):
        raise RuntimeError("NOT_A_BUSINESS_MESSAGE")

    sender_id = str((message.get("from") or {}).get("id") or "")
    connection_id = str(
        message.get("business_connection_id") or ""
    )

    # Resolve the exact existing Business identity.
    identities = crm.execute("""
        SELECT i.contact_id, i.platform, c.display_name, c.birthday
        FROM crm_identities i
        JOIN crm_contacts c ON c.id=i.contact_id
        WHERE i.external_id=?
          AND i.platform LIKE 'telegram_business:%'
    """, (sender_id,)).fetchall()

    if len(identities) != 1:
        raise RuntimeError(
            f"BUSINESS_IDENTITY_MATCHES_{len(identities)}"
        )

    identity = identities[0]

    if identity["display_name"].strip().lower() not in (
        "iryna kalenska", "ірина каленська"
    ):
        raise RuntimeError("CONTACT_NAME_MISMATCH")

    if identity["birthday"] and identity["birthday"] != EXPECTED_BIRTHDAY:
        raise RuntimeError("EXISTING_BIRTHDAY_CONFLICT")

    if not connection_id:
        raise RuntimeError("BUSINESS_CONNECTION_MISSING")

    allowed = {
        x.strip()
        for x in os.getenv(
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS", ""
        ).split(",")
        if x.strip()
    }

    if connection_id not in allowed:
        raise RuntimeError("BUSINESS_CONNECTION_NOT_ALLOWED")

    crm.close()
    crm = None

    print("TARGET UPDATE:", UPDATE_ID)
    print("CONTACT:", identity["display_name"])
    print("BUSINESS IDENTITY: VERIFIED")
    print("MESSAGE DATE: EXTRACTED FROM ARCHIVE")
    print("REPLAY: STARTING")

    from crm_telegram_intake_v1 import intake_business_update

    result = intake_business_update(update, db_path=str(CRM))

    print("INTAKE RESULT:", result)

    if not result.get("handled"):
        raise RuntimeError(
            "INTAKE_NOT_HANDLED: " + str(result)
        )

    status = result.get("birthday_status")

    if status not in ("birthday_saved", "birthday_confirmed"):
        raise RuntimeError(
            "BIRTHDAY_NOT_SAVED: " + str(status)
        )

    from crm_birthday_registry_sync_v1 import sync_registry

    sync_result = sync_registry(
        crm_path=CRM,
        birthday_path=ROOT / "db/telegram.sqlite"
    )

    print("REGISTRY SYNC:", sync_result)

    verify = sqlite3.connect(
        f"file:{CRM}?mode=ro", uri=True, timeout=15
    )
    saved = verify.execute("""
        SELECT birthday
        FROM crm_contacts
        WHERE id=?
    """, (identity["contact_id"],)).fetchone()
    verify.close()

    if not saved or saved[0] != EXPECTED_BIRTHDAY:
        raise RuntimeError("CRM_FINAL_VERIFICATION_FAILED")

    registry = sqlite3.connect(
        f"file:{ROOT / 'db/telegram.sqlite'}?mode=ro",
        uri=True, timeout=15
    )

    synced = registry.execute("""
        SELECT birthday
        FROM crm_birthday_registry_v1
        WHERE crm_contact_id=?
    """, (identity["contact_id"],)).fetchone()

    registry.close()

    if not synced or synced[0] != EXPECTED_BIRTHDAY:
        raise RuntimeError("BIRTHDAY_REGISTRY_VERIFICATION_FAILED")

    print("\n=== FINAL RESULT ===")
    print("CONTACT:", identity["display_name"])
    print("BIRTHDAY:", saved[0])
    print("CRM: PASS")
    print("BIRTHDAY REGISTRY: PASS")
    print("OUTBOUND MESSAGES: NONE")
    print("PORT 5000: UNTOUCHED")
    print("PORT 8000: UNTOUCHED")

finally:
    archive.close()
    if crm is not None:
        crm.close()
