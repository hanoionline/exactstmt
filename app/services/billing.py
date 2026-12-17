from __future__ import annotations

import hashlib
import hmac
import re
from typing import Any
from urllib.parse import quote

from app.config import PLAN_CATALOG, settings
from app.database import Database


def create_vietqr_order(db: Database, user: dict[str, Any], plan_id: str) -> dict[str, Any]:
    if plan_id not in {"starter", "pro"}:
        raise ValueError("Invalid plan_id")
    plan = PLAN_CATALOG[plan_id]
    amount = int(plan["price_vnd"])
    order = db.create_payment_order(
        user_id=user["id"],
        provider="vietqr",
        plan_id=plan_id,
        amount=amount,
        currency="VND",
        pages_to_add=int(plan["pages"]),
    )
    qr_url = (
        f"https://img.vietqr.io/image/{settings.vietqr_bank_bin}-{settings.vietqr_account_no}-compact2.png"
        f"?amount={amount}&addInfo={quote(order['order_code'])}&accountName={quote(settings.vietqr_account_name)}"
    )
    return {
        "order": order,
        "qr_url": qr_url,
        "bank_name": settings.vietqr_bank_name,
        "account_no": settings.vietqr_account_no,
        "account_name": settings.vietqr_account_name,
        "transfer_memo": order["order_code"],
    }


def create_lemonsqueezy_order(db: Database, user: dict[str, Any], plan_id: str) -> dict[str, Any]:
    if plan_id not in {"starter", "pro"}:
        raise ValueError("Invalid plan_id")
    plan = PLAN_CATALOG[plan_id]
    order = db.create_payment_order(
        user_id=user["id"],
        provider="lemonsqueezy",
        plan_id=plan_id,
        amount=int(plan["price_usd"]),
        currency="USD",
        pages_to_add=int(plan["pages"]),
    )
    base_url = (
        settings.lemonsqueezy_starter_url if plan_id == "starter" else settings.lemonsqueezy_pro_url
    )
    checkout_url = ""
    if base_url:
        sep = "&" if "?" in base_url else "?"
        checkout_url = (
            f"{base_url}{sep}checkout[email]={quote(user['email'])}"
            f"&checkout[custom][order_code]={quote(order['order_code'])}"
            f"&checkout[custom][user_id]={user['id']}"
            f"&checkout[custom][plan_id]={plan_id}"
        )
    return {"order": order, "checkout_url": checkout_url, "configured": bool(checkout_url)}


def verify_lemonsqueezy_signature(raw_body: bytes, signature_header: str | None) -> bool:
    if not settings.lemonsqueezy_webhook_secret:
        return True
    if not signature_header:
        return False
    digest = hmac.new(
        settings.lemonsqueezy_webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(digest, signature_header.strip())


def handle_lemonsqueezy_webhook(db: Database, payload: dict[str, Any]) -> dict[str, Any]:
    meta = payload.get("meta") or {}
    event_name = meta.get("event_name", "")
    if event_name not in {"order_created", "subscription_created", "subscription_payment_success"}:
        return {"status": "ignored", "event": event_name}

    custom = meta.get("custom_data") or {}
    data_attrs = (payload.get("data") or {}).get("attributes") or {}
    external_ref = str((payload.get("data") or {}).get("id") or "")

    order_code = str(custom.get("order_code") or "").strip()
    if order_code:
        completed = db.complete_payment_order(order_code, external_ref=external_ref)
        if completed:
            return {"status": "ok", "order": completed}

    # Fallback by user email + plan_id
    email = str(data_attrs.get("user_email") or "").strip().lower()
    plan_id = str(custom.get("plan_id") or "starter")
    if email:
        user = db.get_user_by_email(email)
        if user:
            plan = PLAN_CATALOG.get(plan_id, PLAN_CATALOG["starter"])
            order = db.create_payment_order(
                user_id=user["id"],
                provider="lemonsqueezy",
                plan_id=plan["id"],
                amount=int(plan["price_usd"]),
                currency="USD",
                pages_to_add=int(plan["pages"]),
            )
            completed = db.complete_payment_order(order["order_code"], external_ref=external_ref)
            return {"status": "ok", "order": completed}

    return {"status": "not_matched"}


def handle_vietqr_webhook(db: Database, payload: dict[str, Any]) -> dict[str, Any]:
    """Compatible with SePay / PayOS / Casso bank transfer webhook payloads."""
    memo_text = " ".join(
        str(payload.get(k) or "")
        for k in ("content", "description", "transferContent", "order_code", "addInfo")
    ).upper()
    m = re.search(r"\b(EX[A-F0-9]{8})\b", memo_text)
    if not m:
        return {"status": "ignored", "reason": "No EX order code found in transfer memo"}

    order_code = m.group(1)
    amount_in = int(float(payload.get("transferAmount") or payload.get("amount") or 0))
    external_ref = str(payload.get("referenceCode") or payload.get("id") or "vietqr_tx")

    orders = db.list_payment_orders(limit=200)
    target = next((o for o in orders if o["order_code"] == order_code), None)
    if not target:
        return {"status": "not_found", "order_code": order_code}
    if amount_in > 0 and amount_in < int(target["amount"]):
        return {"status": "underpaid", "expected": target["amount"], "received": amount_in}

    completed = db.complete_payment_order(order_code, external_ref=external_ref)
    return {"status": "ok", "order": completed}
