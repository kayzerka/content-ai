"""Payment matching for reusable WayForPay service links.

A reusable link identifies a product/service, NOT the buyer.
Unmatched payments must remain in a manual reconciliation queue.
"""
from __future__ import annotations
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4


def init_matching_schema(db: sqlite3.Connection) -> None:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS crm_payment_links (
            id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            link_kind TEXT NOT NULL CHECK(link_kind IN ('reusable','individual')),
            provider_link_ref TEXT NOT NULL,
            service_name TEXT NOT NULL,
            contact_id TEXT,
            order_id TEXT,
            UNIQUE(provider,provider_link_ref)
        );
        CREATE TABLE IF NOT EXISTS crm_payment_match_queue (
            id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            provider_payment_id TEXT NOT NULL,
            provider_link_ref TEXT,
            amount_minor INTEGER NOT NULL CHECK(amount_minor>0),
            currency TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'unmatched'
                CHECK(status IN ('unmatched','matched','ignored')),
            order_id TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(provider,provider_payment_id)
        );
    """)


def register_link(db, *, provider: str, link_ref: str, service_name: str,
                  kind: str, contact_id: str | None = None,
                  order_id: str | None = None) -> str:
    if kind not in ("reusable", "individual"):
        raise ValueError("unknown link kind")
    if not provider or not link_ref or not service_name:
        raise ValueError("link identity and service are required")
    if kind == "reusable" and (contact_id or order_id):
        raise ValueError("reusable links cannot be prebound to a buyer")
    if kind == "individual" and (not contact_id or not order_id):
        raise ValueError("individual links require a contact and order")
    link_id = uuid4().hex
    with db:
        db.execute(
            "INSERT INTO crm_payment_links(id,provider,link_kind,provider_link_ref,service_name,contact_id,order_id) VALUES(?,?,?,?,?,?,?)",
            (link_id, provider, kind, link_ref, service_name, contact_id, order_id))
    return link_id


def queue_verified_payment(db, *, provider: str, provider_payment_id: str,
                           provider_link_ref: str | None, amount_minor: int,
                           currency: str) -> str:
    """Call only after verifying provider evidence; never accepts raw webhooks directly."""
    if not provider or not provider_payment_id or amount_minor <= 0 or not currency:
        raise ValueError("invalid payment evidence")
    with db:
        row = db.execute(
            "SELECT * FROM crm_payment_match_queue WHERE provider=? AND provider_payment_id=?",
            (provider, provider_payment_id)).fetchone()
        if row:
            if (row["amount_minor"], row["currency"], row["provider_link_ref"]) != (
                amount_minor, currency, provider_link_ref
            ):
                raise ValueError("conflicting transaction evidence")
            return row["id"]
        queue_id = uuid4().hex
        db.execute(
            "INSERT INTO crm_payment_match_queue(id,provider,provider_payment_id,provider_link_ref,amount_minor,currency,created_at) VALUES(?,?,?,?,?,?,?)",
            (queue_id, provider, provider_payment_id, provider_link_ref,
             amount_minor, currency, datetime.now(timezone.utc).isoformat()))
    return queue_id


def candidate_order(db, queue_id: str) -> str | None:
    """Only individually bound links may produce an automatic candidate.

    Candidate still requires verified transaction evidence and order checks.
    """
    row = db.execute("""
        SELECT q.amount_minor, q.currency, l.link_kind, l.order_id,
               o.amount_minor AS order_amount, o.currency AS order_currency
        FROM crm_payment_match_queue q
        LEFT JOIN crm_payment_links l
          ON l.provider=q.provider AND l.provider_link_ref=q.provider_link_ref
        LEFT JOIN crm_orders o ON o.id=l.order_id
        WHERE q.id=? AND q.status='unmatched'
    """, (queue_id,)).fetchone()
    if not row or row["link_kind"] != "individual":
        return None
    if row["order_id"] and row["currency"] == row["order_currency"] and (
        row["amount_minor"] == row["order_amount"]
    ):
        return row["order_id"]
    return None


def mark_manually_matched(db, *, queue_id: str, order_id: str,
                          authorized: bool = False) -> None:
    """Only call from an authenticated operator flow after independent review."""
    if not authorized:
        raise PermissionError("operator authorization required")
    with db:
        order = db.execute("SELECT id,currency FROM crm_orders WHERE id=?",
                           (order_id,)).fetchone()
        queued = db.execute("SELECT currency,status FROM crm_payment_match_queue WHERE id=?",
                            (queue_id,)).fetchone()
        if not order or not queued or queued["status"] != "unmatched":
            raise ValueError("invalid payment match")
        if order["currency"] != queued["currency"]:
            raise ValueError("currency mismatch")
        db.execute(
            "UPDATE crm_payment_match_queue SET status='matched',order_id=? WHERE id=?",
            (order_id, queue_id))
