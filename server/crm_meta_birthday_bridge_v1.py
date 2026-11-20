"""Verified Instagram professional-chat activation and birthday ingestion.

No sending, no contact creation, no automatic marketing consent.
"""

import os
import sqlite3
from pathlib import Path

from crm_birthday_capture_v1 import REQUEST
from crm_birthday_message_adapter_v1 import (
    meta_message_identity,
    process_professional_message,
)

CRM_PATH = Path(__file__).resolve().parent / "data/crm_v1.sqlite"


def read_owner_id():
    value = os.environ.get("IG_USER_ID", "").strip()
    if value:
        return value

    env_path = Path(__file__).resolve().parent / ".env"

    if not env_path.is_file():
        return ""

    for raw in env_path.read_text(
        encoding="utf-8", errors="replace"
    ).splitlines():
        line = raw.strip()

        if line.startswith("export "):
            line = line[7:].strip()

        if line.startswith("IG_USER_ID="):
            return line.split("=", 1)[1].strip().strip("\"'")

    return ""


def activate_professional_chat(db, platform, chat_id):
    """Allow only a previously unscoped, verified work conversation.

    Existing personal/blocked scopes are never overridden.
    """
    columns = {
        row[1]: row
        for row in db.execute(
            "PRAGMA table_info(crm_v2_chat_scope)"
        )
    }

    required = {"platform", "chat_id", "scope"}

    if not required.issubset(columns):
        raise RuntimeError("CRM_CHAT_SCOPE_SCHEMA_UNSUPPORTED")

    # Refuse unknown mandatory fields rather than guessing values.
    for name, info in columns.items():
        if (
            name not in required
            and info[3]
            and info[4] is None
            and not info[5]
        ):
            raise RuntimeError(
                "CRM_CHAT_SCOPE_REQUIRED_FIELD: " + name
            )

    existing = db.execute(
        """
        SELECT scope FROM crm_v2_chat_scope
        WHERE platform=? AND chat_id=?
        """,
        (platform, chat_id),
    ).fetchall()

    if len(existing) > 1:
        raise RuntimeError("CRM_CHAT_SCOPE_DUPLICATE")

    if existing:
        if existing[0][0] == "professional":
            return "already_professional"
        return "existing_scope_protected"

    db.execute(
        """
        INSERT INTO crm_v2_chat_scope
        (platform, chat_id, scope)
        VALUES (?, ?, 'professional')
        """,
        (platform, chat_id),
    )

    return "professional_activated"


def process_meta_payload(payload, *, crm_path=None):
    if not isinstance(payload, dict):
        raise ValueError("INVALID_META_PAYLOAD")

    owner_id = read_owner_id()

    if not owner_id or not owner_id.isdigit():
        raise RuntimeError("META_OWNER_ID_MISSING_OR_INVALID")

    path = Path(crm_path) if crm_path else CRM_PATH
    results = []

    for entry in payload.get("entry", []) or []:
        for event in entry.get("messaging", []) or []:
            normalized = meta_message_identity(
                event, owner_id=owner_id
            )

            if normalized is None:
                results.append("not_applicable")
                continue

            client_id = normalized["client_external_id"]
            direction = normalized["direction"]
            message_id = normalized["message_id"]
            message_text = normalized["text"]

            with sqlite3.connect(str(path), timeout=30) as db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA busy_timeout=30000")
                db.execute("BEGIN IMMEDIATE")

                identity = db.execute(
                    """
                    SELECT contact_id
                    FROM crm_identities
                    WHERE platform='instagram'
                      AND external_id=?
                    """,
                    (client_id,),
                ).fetchall()

                if len(identity) != 1:
                    results.append(
                        "unknown_or_ambiguous_contact"
                    )
                    continue

                contact_id = identity[0][0]

                # The owner must have sent an actual Meta echo.
                # The normalizer already validates sender,
                # recipient, owner ID and message ID.
                verified_trigger = (
                    direction == "outgoing"
                    and bool(
                        (event.get("message") or {}).get(
                            "is_echo"
                        )
                        or event.get("is_echo")
                    )
                    and bool(REQUEST.search(message_text))
                )

                if verified_trigger:
                    scope_result = activate_professional_chat(
                        db, "instagram", client_id
                    )

                    if scope_result == "existing_scope_protected":
                        results.append(scope_result)
                        continue

                result = process_professional_message(
                    db,
                    platform="instagram",
                    chat_id=client_id,
                    message_id=message_id,
                    contact_id=contact_id,
                    direction=direction,
                    text=message_text,
                )

                status = result.get("status")

                if status in ("created", "duplicate"):
                    db.commit()
                    results.append(status)
                    continue

                if status == "skipped" and result.get(
                    "reason"
                ) in (
                    "chat_not_allowed",
                    "unknown_contact",
                ):
                    results.append(result["reason"])
                    continue

                raise RuntimeError(
                    "CRM_MESSAGE_INGEST_FAILED: "
                    + repr(result)
                )

    return {
        "status": "processed",
        "results": results,
    }
