"""Monobank FOP statement adapter. No credentials stored or requests on import.

Official personal API: https://api.monobank.ua/docs/index.html
The API token must be supplied from server-side environment/secrets.
A bank credit is evidence of money movement, not buyer identity.
"""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote
import json
import urllib.request


BASE_URL = "https://api.monobank.ua"


def statement_url(account_id: str, from_ts: int, to_ts: int) -> str:
    if not account_id or "/" in account_id or from_ts < 0 or to_ts <= from_ts:
        raise ValueError("invalid statement window or account")
    if to_ts - from_ts > 31 * 24 * 3600:
        raise ValueError("statement window too large")
    return (BASE_URL + "/personal/statement/" + quote(account_id, safe="")
            + "/" + str(from_ts) + "/" + str(to_ts))


def client_info_url() -> str:
    return BASE_URL + "/personal/client-info"


def fetch_json(url: str, *, token: str, timeout: float = 10.0):
    """Read-only API request; caller must apply Monobank rate limits."""
    if not token:
        raise ValueError("Monobank token is not configured")
    if not url.startswith(BASE_URL + "/personal/"):
        raise ValueError("unapproved API endpoint")
    request = urllib.request.Request(
        url, headers={"X-Token": token, "Accept": "application/json"},
        method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def normalized_credits(statement: list, *, account_id: str):
    """Yield bank credits; preserve amount in integer minor units.

    Exclude obvious internal reversals only after separate reconciliation;
    do not infer customer identities from description or amount.
    """
    for row in statement:
        amount = row.get("amount")
        if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            continue
        tx_id = str(row.get("id") or "").strip()
        if not tx_id:
            continue
        yield {
            "provider": "monobank",
            "provider_payment_id": account_id + ":" + tx_id,
            "amount_minor": amount,
            "currency_code": row.get("currencyCode"),
            "description": str(row.get("description") or "")[:500],
            "time": row.get("time"),
            "account_id": account_id,
            "is_customer_payment": None,
        }


def ensure_mono_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS crm_mono_credits (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            bank_transaction_id TEXT NOT NULL,
            amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
            currency_code INTEGER,
            description TEXT,
            transaction_time INTEGER,
            classification TEXT NOT NULL DEFAULT 'unreviewed'
              CHECK(classification IN ('unreviewed','customer_transfer','wayforpay_payout','internal','other')),
            created_at TEXT NOT NULL,
            UNIQUE(account_id,bank_transaction_id)
        );
        CREATE TABLE IF NOT EXISTS crm_mono_sync_state (
            account_id TEXT PRIMARY KEY,
            last_successful_to INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        );
    """)


def store_credits(db, credits):
    """Idempotent storage; does not create CRM purchases or warm contacts."""
    import uuid
    added = 0
    with db:
        for credit in credits:
            if credit["provider"] != "monobank":
                raise ValueError("unexpected provider")
            tx_id = credit["provider_payment_id"].split(":", 1)[-1]
            if not tx_id:
                raise ValueError("empty bank transaction")
            existing = db.execute(
                "SELECT amount_minor,currency_code FROM crm_mono_credits "
                "WHERE account_id=? AND bank_transaction_id=?",
                (credit["account_id"], tx_id)).fetchone()
            if existing:
                if (existing["amount_minor"], existing["currency_code"]) != (
                    credit["amount_minor"], credit["currency_code"]
                ):
                    raise ValueError("conflicting bank transaction")
                continue
            db.execute("""
                INSERT INTO crm_mono_credits(
                    id,account_id,bank_transaction_id,amount_minor,currency_code,
                    description,transaction_time,created_at)
                VALUES(?,?,?,?,?,?,?,?)
            """, (
                uuid.uuid4().hex, credit["account_id"], tx_id,
                credit["amount_minor"], credit["currency_code"],
                credit["description"], credit["time"],
                datetime.now(timezone.utc).isoformat(),
            ))
            added += 1
    return added


def save_sync_cursor(db, account_id: str, to_ts: int):
    """Advance cursor only after complete successful fetch and storage."""
    with db:
        db.execute("""
            INSERT INTO crm_mono_sync_state(account_id,last_successful_to,updated_at)
            VALUES(?,?,?)
            ON CONFLICT(account_id) DO UPDATE SET
              last_successful_to=max(last_successful_to,excluded.last_successful_to),
              updated_at=excluded.updated_at
        """, (account_id, to_ts, datetime.now(timezone.utc).isoformat()))
