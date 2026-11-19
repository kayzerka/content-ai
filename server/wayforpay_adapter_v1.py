"""WayForPay payment evidence validation. No live network calls or credentials.

Docs: https://wiki.wayforpay.com/en/view/852102
      https://wiki.wayforpay.com/en/view/852117
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
import hmac


CALLBACK_SIGNATURE_FIELDS = (
    "merchantAccount", "orderReference", "amount", "currency",
    "authCode", "cardPan", "transactionStatus", "reasonCode",
)


def signature(secret: str, values) -> str:
    if not secret:
        raise ValueError("WayForPay merchant secret is required")
    message = ";".join(str(v) for v in values).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.md5).hexdigest()


def verify_callback(payload: dict, *, merchant_account: str, merchant_secret: str) -> bool:
    """Verify merchant, required fields, and WayForPay HMAC-MD5 signature."""
    if payload.get("merchantAccount") != merchant_account:
        return False
    if any(k not in payload or payload[k] is None for k in CALLBACK_SIGNATURE_FIELDS):
        return False
    received = payload.get("merchantSignature")
    if not isinstance(received, str) or len(received) != 32:
        return False
    expected = signature(merchant_secret, [payload[k] for k in CALLBACK_SIGNATURE_FIELDS])
    return hmac.compare_digest(received.lower(), expected.lower())


def amount_to_minor(amount) -> int:
    """Exact decimal conversion; never use floating point arithmetic for money."""
    try:
        value = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("invalid amount") from exc
    if not value.is_finite() or value <= 0 or value.as_tuple().exponent < -2:
        raise ValueError("invalid monetary precision or amount")
    return int(value * 100)


def check_status_request(merchant_account: str, merchant_secret: str,
                         order_reference: str) -> dict:
    """Build authenticated CHECK_STATUS payload for POST to WayForPay API."""
    if not merchant_account or not order_reference:
        raise ValueError("merchant and order reference are required")
    return {
        "transactionType": "CHECK_STATUS",
        "merchantAccount": merchant_account,
        "orderReference": order_reference,
        "merchantSignature": signature(
            merchant_secret, (merchant_account, order_reference)),
        "apiVersion": 1,
    }


def validated_approved_payment(payload: dict, *, merchant_account: str,
                               merchant_secret: str, expected_reference: str,
                               expected_currency: str,
                               expected_amount_minor: int) -> dict:
    """Only approve exact, signed, order-bound evidence.

    An invoice for a full amount is not evidence for a partial installment:
    installments need their own provider reference/order mapping.
    """
    if not verify_callback(payload, merchant_account=merchant_account,
                           merchant_secret=merchant_secret):
        raise PermissionError("invalid WayForPay signature")
    if payload["orderReference"] != expected_reference:
        raise ValueError("order reference mismatch")
    if payload["transactionStatus"] != "Approved":
        raise ValueError("payment not approved")
    if payload["currency"] != expected_currency:
        raise ValueError("currency mismatch")
    amount_minor = amount_to_minor(payload["amount"])
    if amount_minor != expected_amount_minor:
        raise ValueError("amount mismatch")
    return {
        "provider": "wayforpay",
        "provider_payment_id": expected_reference,
        "amount_minor": amount_minor,
        "currency": expected_currency,
    }
