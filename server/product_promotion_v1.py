"""Product promotion V1. Fail-closed planning; no network or outbound operations."""
from __future__ import annotations

import argparse
import json
import sqlite3
import uuid
from pathlib import Path

POLICY_VERSION = "SOFT_SALES_V1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS promo_low_ticket_products (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
 price_minor INTEGER CHECK(price_minor IS NULL OR price_minor >= 0),
 currency TEXT NOT NULL DEFAULT 'EUR',
 active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
 crm_product_id TEXT UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promo_high_ticket_products (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
 price_minor INTEGER CHECK(price_minor IS NULL OR price_minor >= 0),
 currency TEXT NOT NULL DEFAULT 'EUR',
 active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
 crm_product_id TEXT UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promo_free_gifts (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
 asset_ref TEXT, active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promo_funnel_templates (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, steps_json TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promo_client_journeys (
 id TEXT PRIMARY KEY, contact_id TEXT NOT NULL, funnel_id TEXT,
 stage TEXT NOT NULL DEFAULT 'analysis',
 state TEXT NOT NULL DEFAULT 'draft'
 CHECK(state IN ('draft','paused','active','completed','cancelled')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promo_ai_decisions (
 id TEXT PRIMARY KEY, contact_id TEXT NOT NULL, journey_id TEXT,
 input_fingerprint TEXT, decision_json TEXT NOT NULL,
 policy_version TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promo_action_drafts (
 id TEXT PRIMARY KEY, contact_id TEXT NOT NULL, journey_id TEXT,
 channel TEXT NOT NULL CHECK(channel IN ('instagram','telegram','internal')),
 action_kind TEXT NOT NULL, content TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'draft'
 CHECK(status IN ('draft','approved','cancelled')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_promo_journeys_contact ON promo_client_journeys(contact_id);
CREATE INDEX IF NOT EXISTS idx_promo_decisions_contact ON promo_ai_decisions(contact_id);
CREATE INDEX IF NOT EXISTS idx_promo_actions_contact ON promo_action_drafts(contact_id);
"""

def install(conn: sqlite3.Connection) -> None:
    """Idempotent additive migration; never removes existing CRM data."""
    conn.executescript(SCHEMA)

def evaluate(contact: dict, products: dict | None = None) -> dict:
    """Deterministic next-action policy; always draft-only."""
    products = products or {}
    if contact.get("opted_out") or contact.get("do_not_contact"):
        step, reason = "stop", "opt_out"
    elif not contact.get("professional_scope_approved"):
        step, reason = "review_scope", "not_allowlisted"
    elif not contact.get("evidence_of_interest"):
        step, reason = "review_context", "no_verified_interest"
    elif contact.get("purchase_confirmed"):
        step, reason = "aftercare", "verified_purchase"
    elif contact.get("requested_consultation"):
        step, reason = "consultation_draft", "explicit_request"
    elif contact.get("requested_paid_offer") and products.get("low_ticket_active"):
        step, reason = "low_ticket_draft", "explicit_request"
    elif contact.get("requested_gift") and products.get("gift_active"):
        step, reason = "gift_draft", "explicit_request"
    else:
        step, reason = "value_draft", "relevant_interest"
    return {"policy": POLICY_VERSION, "next_step": step, "reason": reason, "send_allowed": False}

def create_draft(conn: sqlite3.Connection, contact_id: str, decision: dict,
                 text: str, channel: str = "internal") -> str:
    """Persist a proposed action; never dispatch it."""
    if not text.strip() or channel not in ("instagram", "telegram", "internal"):
        raise ValueError("invalid draft")
    if decision.get("next_step") in ("stop", "review_scope", "review_context"):
        raise ValueError("decision does not authorize drafting")
    identifier = uuid.uuid4().hex
    conn.execute(
        "INSERT INTO promo_action_drafts "
        "(id,contact_id,channel,action_kind,content) VALUES (?,?,?,?,?)",
        (identifier, contact_id, channel, decision["next_step"], text)
    )
    return identifier

def self_test() -> None:
    assert evaluate({})["next_step"] == "review_scope"
    assert evaluate({"professional_scope_approved": True})["next_step"] == "review_context"
    base = {"professional_scope_approved": True, "evidence_of_interest": True}
    assert evaluate(base)["next_step"] == "value_draft"
    assert evaluate({**base, "opted_out": True})["next_step"] == "stop"
    assert evaluate({**base, "requested_consultation": True})["next_step"] == "consultation_draft"
    assert evaluate({**base, "requested_gift": True}, {"gift_active": True})["next_step"] == "gift_draft"
    assert all(not evaluate(c)["send_allowed"] for c in (base, {**base, "opted_out": True}))
    print("SELF_TEST: PASS; SEND_ALLOWED: FALSE")

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    if args.install:
        if not args.db.is_file():
            raise SystemExit("Database not found; refusing to create a new production DB")
        with sqlite3.connect(args.db, timeout=30) as conn:
            conn.execute("PRAGMA busy_timeout=30000")
            install(conn)
            print("SCHEMA: READY; INTEGRITY:", conn.execute("PRAGMA integrity_check").fetchone()[0])
            print("PROMO_TABLES:", conn.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name LIKE 'promo_%'"
            ).fetchone()[0])
        print("MESSAGES_SENT: 0")

if __name__ == "__main__":
    main()
