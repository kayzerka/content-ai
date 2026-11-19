"""Product Promotion V1.2: safe, offline, draft-only journey planning.

Does not call an LLM, access contacts, quote prices, or send messages.
Only owner-approved products can appear in customer-facing suggestions.
"""
from __future__ import annotations
import argparse
import json
import sqlite3
from pathlib import Path

TABLES = {"low": "promo_low_ticket_products", "high": "promo_high_ticket_products"}
ROUTES = {
    "karma_review": "mentorship_3m",
    "numerology_self": "numerology_course",
    "bv_session": "bv_training",
    "bv_package": "bv_training",
}
STAGES = ("discovery", "free_consultation", "low_ticket", "aftercare", "high_ticket_review", "specialist_handoff")

def approved(db: sqlite3.Connection, tier: str, product_id: str) -> dict | None:
    if tier not in TABLES:
        raise ValueError("invalid tier")
    db.row_factory = sqlite3.Row
    row = db.execute(
        f"SELECT id,name,description,client_needs,benefits,limitations FROM {TABLES[tier]} "
        "WHERE id=? AND active=1 AND review_status='approved'",
        (product_id,),
    ).fetchone()
    if row is None:
        return None
    result = dict(row)
    if not all(str(result[k]).strip() for k in ("description", "client_needs", "benefits", "limitations")):
        return None
    return result  # Prices intentionally not selected.

def plan(db: sqlite3.Connection, context: dict, product_id: str = "bv_session") -> dict:
    def result(status, reason, **extra):
        return {"status": status, "reason": reason, "send_allowed": False, **extra}
    if context.get("opted_out") or context.get("do_not_contact"):
        return result("stop", "opt_out")
    if not context.get("professional_scope_approved") or not context.get("consent_confirmed"):
        return result("hold", "scope_or_consent_missing")
    if context.get("acute_pain") or context.get("worsening_symptoms"):
        return result("medical_review", "medical_evaluation_first", specialist_review=True,
                      guidance="За гострого болю або погіршення стану зверніться до лікаря; БВ не замінює медичної допомоги.")
    if not context.get("evidence_of_interest"):
        return result("hold", "no_verified_interest")
    product = approved(db, "low", product_id)
    if not product:
        return result("hold", "product_not_approved")
    if context.get("purchase_confirmed") is True:
        next_id = ROUTES.get(product_id)
        next_product = approved(db, "high", next_id) if next_id else None
        return result("aftercare", "verified_purchase",
                      suggested_next_product=next_product["id"] if next_product and context.get("requested_more_information") else None,
                      next_action="ask_for_feedback_without_upsell_pressure")
    if context.get("requested_booking") or context.get("requested_price"):
        return result("specialist_handoff", "explicit_commercial_intent",
                      product_id=product["id"], next_action="human_review",
                      bv_price_exception_eligible=(product_id == "bv_session"))
    return result("value_draft", "approved_product_and_interest",
                  product_id=product["id"],
                  verified_description=product["description"],
                  verified_benefits=product["benefits"],
                  next_action="human_review")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        with sqlite3.connect(":memory:") as db:
            db.executescript("CREATE TABLE promo_low_ticket_products(id TEXT,name TEXT,description TEXT,client_needs TEXT,benefits TEXT,limitations TEXT,active INTEGER,review_status TEXT);"
                             "CREATE TABLE promo_high_ticket_products(id TEXT,name TEXT,description TEXT,client_needs TEXT,benefits TEXT,limitations TEXT,active INTEGER,review_status TEXT);")
            base={"professional_scope_approved":True,"consent_confirmed":True,"evidence_of_interest":True}
            assert plan(db, base)["reason"] == "product_not_approved"
            assert plan(db, {**base,"acute_pain":True})["status"] == "medical_review"
            assert plan(db, {**base,"opted_out":True})["status"] == "stop"
        print("SELF_TEST: PASS")
    if not args.db.is_file():
        raise SystemExit("Database not found")
    with sqlite3.connect(args.db) as db:
        for tier, table in TABLES.items():
            count = db.execute(f"SELECT COUNT(*) FROM {table} WHERE active=1 AND review_status='approved'").fetchone()[0]
            print(f"{tier.upper()}_APPROVED_ACTIVE:", count)
        print("SAMPLE_PLAN:", json.dumps(plan(db, {"professional_scope_approved":True,"consent_confirmed":True,"evidence_of_interest":True}), ensure_ascii=False))
    print("SEND_ALLOWED: FALSE; PRICES_DISCLOSED: 0")

if __name__ == "__main__":
    main()
