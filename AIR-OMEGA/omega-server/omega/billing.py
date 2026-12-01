"""Paystack payments (replaces PayPal).

Flow
  1. POST /billing/checkout  → we create a `pending` payment row and ask Paystack for a checkout URL
  2. Customer pays on Paystack's hosted page
  3. Two independent confirmations, either one is enough (the other becomes a no-op):
       a. GET  /billing/callback  — browser redirect; we VERIFY with Paystack's API, never trust the URL
       b. POST /billing/webhook   — server-to-server; authenticated with HMAC-SHA512 signature
  4. Activation is idempotent (row lock + status check) and validates amount + currency.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid

import requests
from flask import Blueprint, current_app, g, jsonify, redirect, request
from psycopg.types.json import Jsonb

from . import db, emailer, security
from .auth import require_auth
from .http import client_ip, fail
from .plans import Plan

log = logging.getLogger("omega.billing")
bp = Blueprint("billing", __name__, url_prefix="/billing")
PAYSTACK_BASE = "https://api.paystack.co"


class PaystackError(Exception):
    pass


class PaystackClient:
    def __init__(self, secret_key: str, session: requests.Session | None = None, timeout: int = 20):
        self.secret = secret_key
        self.http = session or requests.Session()
        self.timeout = timeout

    def _call(self, method: str, path: str, **kw) -> dict:
        try:
            r = self.http.request(
                method, f"{PAYSTACK_BASE}{path}", timeout=self.timeout,
                headers={"Authorization": f"Bearer {self.secret}", "Content-Type": "application/json"}, **kw)
            data = r.json()
        except (requests.RequestException, ValueError) as e:
            raise PaystackError(f"Paystack unreachable: {e}") from e
        if r.status_code >= 400 or not data.get("status"):
            raise PaystackError(data.get("message") or f"Paystack error {r.status_code}")
        return data["data"]

    def initialize(self, *, email: str, amount_minor: int, currency: str, reference: str,
                   callback_url: str, metadata: dict) -> dict:
        return self._call("POST", "/transaction/initialize", json={
            "email": email, "amount": amount_minor, "currency": currency, "reference": reference,
            "callback_url": callback_url, "metadata": metadata})

    def verify(self, reference: str) -> dict:
        return self._call("GET", f"/transaction/verify/{reference}")


def S():
    return current_app.config["OMEGA"]


def PLANS() -> dict[str, Plan]:
    return current_app.config["PLANS"]


def client() -> PaystackClient:
    # Tests replace this by putting a fake at app.config["PAYSTACK_CLIENT"].
    return current_app.config.get("PAYSTACK_CLIENT") or PaystackClient(S().paystack_secret_key)


def valid_signature(secret: str, raw_body: bytes, header_sig: str | None) -> bool:
    if not secret or not header_sig:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, header_sig.strip().lower())


def _slim(data: dict) -> dict:
    """Keep only what we need (data minimisation) — no card/bank authorisation details."""
    keys = ("id", "status", "reference", "amount", "currency", "channel", "paid_at", "gateway_response")
    out = {k: data.get(k) for k in keys}
    out["customer_email"] = (data.get("customer") or {}).get("email")
    return out


# ── Core: idempotent activation ─────────────────────────────────────────────
def activate_payment(reference: str, data: dict, plans: dict[str, Plan] | None = None) -> str:
    """Apply a Paystack transaction to our records.

    Returns one of: activated | already | not_successful | mismatch | unknown
    """
    plans = plans or PLANS()
    with db.transaction() as conn:
        pay = conn.execute("select * from payments where reference=%s for update", (reference,)).fetchone()
        if not pay:
            return "unknown"
        if pay["status"] == "success":
            return "already"

        status = (data.get("status") or "").lower()
        if status != "success":
            new = "abandoned" if status == "abandoned" else ("failed" if status == "failed" else pay["status"])
            conn.execute("update payments set status=%s, updated_at=now() where id=%s", (new, pay["id"]))
            return "not_successful"

        paid_amount = int(data.get("amount") or 0)
        paid_cur = (data.get("currency") or "").upper()
        if paid_amount != pay["amount_minor"] or paid_cur != pay["currency"].upper():
            conn.execute(
                "update payments set status='failed', failure_reason=%s, provider_payload=%s, updated_at=now() where id=%s",
                (f"amount_mismatch expected={pay['amount_minor']} {pay['currency']} got={paid_amount} {paid_cur}",
                 Jsonb(_slim(data)), pay["id"]))
            log.error("Payment %s amount/currency mismatch — NOT activated", reference)
            return "mismatch"

        plan = plans.get(pay["plan"])
        if not plan or not plan.paid:
            conn.execute("update payments set status='failed', failure_reason='unknown_plan', updated_at=now() where id=%s",
                         (pay["id"],))
            return "mismatch"

        conn.execute(
            "update payments set status='success', paid_at=now(), provider_payload=%s, failure_reason=null, updated_at=now() where id=%s",
            (Jsonb(_slim(data)), pay["id"]))
        # Stack time: extend from whichever is later — now, or the current expiry.
        user = conn.execute(
            """update users set tier=%s,
                   tier_expires_at = greatest(coalesce(tier_expires_at, now()), now()) + make_interval(days => %s)
               where id=%s returning email, tier_expires_at""",
            (plan.key, plan.duration_days, pay["user_id"])).fetchone()

    try:
        emailer.send_receipt(S(), user["email"], plan.name, plan.display_price(),
                             user["tier_expires_at"].strftime("%d %b %Y"), reference)
    except Exception:  # noqa: BLE001 — a failed receipt must never undo an activation
        log.exception("Receipt e-mail failed for %s", reference)
    return "activated"


# ── Routes ──────────────────────────────────────────────────────────────────
@bp.get("/plans")
def plans():
    s = S()
    return jsonify({
        "success": True,
        "configured": bool(s.paystack_secret_key),
        "currency": s.paystack_currency,
        "plans": [{"key": p.key, "name": p.name, "price_minor": p.price_minor, "price": p.display_price(),
                   "currency": p.currency, "duration_days": p.duration_days, "limits": p.limits,
                   "tagline": p.tagline} for p in PLANS().values()],
    })


@bp.post("/checkout")
@require_auth()
def checkout():
    s = S()
    if not s.paystack_secret_key:
        return fail("Payments are not configured on this server.", 503)
    plan_key = (request.get_json(silent=True) or {}).get("tier") or (request.get_json(silent=True) or {}).get("plan")
    plan = PLANS().get(plan_key or "")
    if not plan or not plan.paid:
        return fail("Choose a valid paid plan.")
    if security.rate_limited(f"checkout:{g.user['id']}", 10, 3600):
        return fail("Too many checkout attempts. Try again later.", 429)

    reference = f"omega_{uuid.uuid4().hex}"
    db.execute(
        "insert into payments(user_id, reference, plan, amount_minor, currency) values (%s,%s,%s,%s,%s)",
        (g.user["id"], reference, plan.key, plan.price_minor, plan.currency))
    try:
        data = client().initialize(
            email=g.user["email"], amount_minor=plan.price_minor, currency=plan.currency, reference=reference,
            callback_url=f"{s.base_url}/billing/callback",
            metadata={"user_id": str(g.user["id"]), "plan": plan.key})
    except PaystackError as e:
        db.execute("update payments set status='failed', failure_reason=%s, updated_at=now() where reference=%s",
                   (str(e)[:200], reference))
        log.error("Paystack initialize failed: %s", e)
        return fail("Could not start checkout. Please try again.", 502)
    return jsonify({"success": True, "authorization_url": data["authorization_url"], "reference": reference,
                    "approval_url": data["authorization_url"]})  # approval_url kept for older front-ends


@bp.get("/callback")
def callback():
    """Browser lands here after paying. The URL proves nothing — we ask Paystack."""
    s = S()
    ref = (request.args.get("reference") or request.args.get("trxref") or "").strip()
    outcome = "failed"
    if ref and not security.rate_limited(f"callback:{client_ip()}", 60, 600):
        try:
            data = client().verify(ref)
            res = activate_payment(ref, data)
            outcome = "success" if res in ("activated", "already") else "failed"
        except PaystackError:
            log.exception("Verify failed for %s", ref)
            outcome = "pending"  # webhook may still confirm it
    return redirect(f"{s.base_url}/?payment={outcome}")


@bp.post("/webhook")
def webhook():
    s = S()
    raw = request.get_data(cache=False)
    if not valid_signature(s.paystack_secret_key, raw, request.headers.get("x-paystack-signature")):
        return jsonify({"success": False}), 401
    try:
        event = json.loads(raw)
    except ValueError:
        return jsonify({"success": False}), 400
    data = event.get("data") or {}
    ref = data.get("reference")
    db.execute("insert into webhook_events(provider, event, reference, payload) values ('paystack',%s,%s,%s)",
               (event.get("event"), ref, Jsonb(_slim(data) if data else {})))
    if event.get("event") == "charge.success" and ref:
        result = activate_payment(ref, data)
        log.info("Paystack webhook %s → %s", ref, result)
    return jsonify({"success": True}), 200


@bp.get("/history")
@require_auth()
def history():
    rows = db.query(
        "select reference, plan, amount_minor, currency, status, paid_at, created_at from payments "
        "where user_id=%s order by created_at desc limit 25", (g.user["id"],))
    for r in rows:
        r["paid_at"] = r["paid_at"].isoformat() if r["paid_at"] else None
        r["created_at"] = r["created_at"].isoformat()
    return jsonify({"success": True, "payments": rows})
