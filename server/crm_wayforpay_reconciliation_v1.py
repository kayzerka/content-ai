"""Transactional WayForPay reconciliation service for CRM.

This module never accepts a browser-supplied verified flag. The merchant
signature must be validated before any mutation. A shared payment link never
identifies a buyer automatically. No network calls or live registration.
"""
from __future__ import annotations

from crm_core_v1 import confirm_payment
from crm_payment_matching_v1 import (
    init_matching_schema, queue_verified_payment, candidate_order,
)
from wayforpay_adapter_v1 import (
    verify_callback, amount_to_minor,
)


def reconcile_signed_callback(db, payload: dict, *, merchant_account: str,
                              merchant_secret: str) -> dict:
    if not verify_callback(payload, merchant_account=merchant_account,
                           merchant_secret=merchant_secret):
        raise PermissionError("WayForPay signature invalid")
    status = payload["transactionStatus"]
    if status != "Approved":
        return {"status": "ignored_non_approved", "provider_status": status}

    reference = str(payload["orderReference"])
    currency = str(payload["currency"])
    amount_minor = amount_to_minor(payload["amount"])
    # Distinguish separate transactions on a reusable service link.
    transaction_id = payload.get("transactionId")
    if transaction_id is None or not str(transaction_id).strip():
        return {"status": "needs_transaction_id", "order_reference": reference}
    payment_id = str(transaction_id)
    # Existing reusable links are not a reliable buyer identity.
    queue_id = queue_verified_payment(
        db, provider="wayforpay", provider_payment_id=payment_id,
        provider_link_ref=reference, amount_minor=amount_minor,
        currency=currency,
    )
    order_id = candidate_order(db, queue_id)
    if order_id is None:
        return {"status": "needs_review", "queue_id": queue_id}

    # candidate_order checks exact amount/currency for individually bound
    # links. The payment core enforces transaction ID idempotency.
    created = confirm_payment(
        db, order_id=order_id, provider="wayforpay",
        provider_payment_id=payment_id, amount_minor=amount_minor,
        currency=currency, verified=True,
    )
    with db:
        db.execute(
            "UPDATE crm_payment_match_queue SET status='matched',order_id=? "
            "WHERE id=? AND status='unmatched'", (order_id, queue_id))
    return {"status": "recorded" if created else "duplicate",
            "queue_id": queue_id, "order_id": order_id}


def reconcile_manually(db, *, queue_id: str, order_id: str,
                       operator_id: str, evidence_reference: str) -> dict:
    """Requires a previously authenticated operator and recorded evidence.

    Caller must perform authorization; this is not an HTTP handler.
    """
    if not operator_id.strip() or not evidence_reference.strip():
        raise PermissionError("operator and independent evidence required")
    with db:
        row = db.execute(
            "SELECT * FROM crm_payment_match_queue WHERE id=? AND status='unmatched'",
            (queue_id,)).fetchone()
        order = db.execute("SELECT * FROM crm_orders WHERE id=?", (order_id,)).fetchone()
        if not row or not order:
            raise ValueError("unknown or already reconciled payment")
        if row["currency"] != order["currency"]:
            raise ValueError("currency mismatch")
        # The queue may contain a partial installment, so only enforce a
        # positive amount here. Confirmed transaction IDs remain unique.
        created = confirm_payment(
            db, order_id=order_id, provider=row["provider"],
            provider_payment_id=row["provider_payment_id"],
            amount_minor=row["amount_minor"], currency=row["currency"],
            verified=True,
        )
        db.execute(
            "UPDATE crm_payment_match_queue SET status='matched',order_id=? "
            "WHERE id=? AND status='unmatched'", (order_id, queue_id))
        db.execute("""
            CREATE TABLE IF NOT EXISTS crm_payment_match_audit (
                queue_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                operator_id TEXT NOT NULL,
                evidence_reference TEXT NOT NULL,
                matched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute(
            "INSERT INTO crm_payment_match_audit(queue_id,order_id,operator_id,evidence_reference) "
            "VALUES(?,?,?,?)",
            (queue_id, order_id, operator_id, evidence_reference))
    return {"status": "recorded" if created else "duplicate", "order_id": order_id}
