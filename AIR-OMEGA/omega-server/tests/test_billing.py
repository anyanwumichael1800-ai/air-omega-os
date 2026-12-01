import hashlib
import hmac
import json

from conftest import auth
from omega import db


def _pay_data(ref, amount, status="success", currency="NGN"):
    return {"status": status, "reference": ref, "amount": amount, "currency": currency,
            "channel": "card", "customer": {"email": "x@example.com"}, "id": 99,
            "authorization": {"last4": "4081", "card_type": "visa"}}


def _sign(body: bytes, secret="sk_test_secret"):
    return hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()


def _start(client, token, tier="monthly"):
    r = client.post("/billing/checkout", headers=auth(token), json={"tier": tier})
    assert r.status_code == 200, r.get_json()
    return r.get_json()["reference"]


def test_plans_are_public_and_priced_in_ngn(client):
    d = client.get("/billing/plans").get_json()
    by = {p["key"]: p for p in d["plans"]}
    assert d["configured"] and by["monthly"]["price_minor"] == 1_500_000 and by["monthly"]["price"] == "₦15,000"
    assert by["free"]["limits"]["chat"] == 15


def test_checkout_requires_login_and_valid_plan(client, make_user):
    assert client.post("/billing/checkout", json={"tier": "monthly"}).status_code == 401
    token, *_ = make_user()
    assert client.post("/billing/checkout", headers=auth(token), json={"tier": "free"}).status_code == 400
    assert client.post("/billing/checkout", headers=auth(token), json={"tier": "platinum"}).status_code == 400


def test_checkout_sends_amount_in_kobo_and_stores_pending(client, make_user, paystack):
    token, email, _ = make_user()
    ref = _start(client, token, "weekly")
    sent = paystack.initialized[-1]
    assert sent["amount_minor"] == 500_000 and sent["currency"] == "NGN" and sent["email"] == email
    assert sent["callback_url"] == "http://localhost:5000/billing/callback"
    row = db.one("select * from payments where reference=%s", (ref,))
    assert row["status"] == "pending" and row["plan"] == "weekly"


def test_callback_verifies_with_paystack_and_activates(client, make_user, paystack, outbox):
    token, email, uid = make_user()
    ref = _start(client, token, "monthly")
    paystack.verify_result = _pay_data(ref, 1_500_000)
    r = client.get(f"/billing/callback?reference={ref}")
    assert r.status_code == 302 and r.headers["Location"].endswith("/?payment=success")
    me = client.get("/auth/me", headers=auth(token)).get_json()
    assert me["tier"] == "monthly" and me["tier_expires"]
    assert "payment received" in outbox.sent[-1]["subject"]
    # card details are not stored
    stored = db.one("select provider_payload from payments where reference=%s", (ref,))["provider_payload"]
    assert "authorization" not in stored and "4081" not in json.dumps(stored)


def test_callback_cannot_be_used_to_get_free_upgrade(client, make_user, paystack):
    """The old PayPal route upgraded anyone who hit the URL. Paystack must say 'success'."""
    token, *_ = make_user()
    ref = _start(client, token, "yearly")
    paystack.verify_result = _pay_data(ref, 12_000_000, status="abandoned")
    r = client.get(f"/billing/callback?reference={ref}")
    assert r.headers["Location"].endswith("payment=failed")
    assert client.get("/auth/me", headers=auth(token)).get_json()["tier"] == "free"
    # a made-up reference does nothing either
    paystack.verify_result = _pay_data("omega_fake", 12_000_000)
    assert client.get("/billing/callback?reference=omega_fake").headers["Location"].endswith("payment=failed")


def test_underpayment_is_rejected(client, make_user, paystack):
    token, *_ = make_user()
    ref = _start(client, token, "yearly")
    paystack.verify_result = _pay_data(ref, 100)           # paid ₦1 for a yearly plan
    client.get(f"/billing/callback?reference={ref}")
    assert client.get("/auth/me", headers=auth(token)).get_json()["tier"] == "free"
    assert db.one("select status, failure_reason from payments where reference=%s", (ref,))["status"] == "failed"


def test_wrong_currency_is_rejected(client, make_user, paystack):
    token, *_ = make_user()
    ref = _start(client, token, "weekly")
    paystack.verify_result = _pay_data(ref, 500_000, currency="USD")
    client.get(f"/billing/callback?reference={ref}")
    assert client.get("/auth/me", headers=auth(token)).get_json()["tier"] == "free"


def test_webhook_rejects_bad_signature(client, make_user):
    raw = json.dumps({"event": "charge.success", "data": {"reference": "x"}}).encode()
    assert client.post("/billing/webhook", data=raw, headers={"x-paystack-signature": "bad"}).status_code == 401
    assert client.post("/billing/webhook", data=raw).status_code == 401
    assert client.post("/billing/webhook", data=raw, headers={"x-paystack-signature": _sign(raw, "other-secret")}).status_code == 401


def test_webhook_activates_and_is_idempotent_with_callback(client, make_user, paystack):
    token, _, uid = make_user()
    ref = _start(client, token, "weekly")
    raw = json.dumps({"event": "charge.success", "data": _pay_data(ref, 500_000)}).encode()
    sig = {"x-paystack-signature": _sign(raw)}
    assert client.post("/billing/webhook", data=raw, headers=sig).status_code == 200
    first = db.one("select tier_expires_at from users where id=%s", (uid,))["tier_expires_at"]
    # Paystack retries + the browser callback arrives afterwards: must NOT add another 7 days
    assert client.post("/billing/webhook", data=raw, headers=sig).status_code == 200
    paystack.verify_result = _pay_data(ref, 500_000)
    client.get(f"/billing/callback?reference={ref}")
    assert db.one("select tier_expires_at from users where id=%s", (uid,))["tier_expires_at"] == first
    assert db.one("select count(*) as n from payments where status='success'")["n"] == 1
    assert db.one("select count(*) as n from webhook_events")["n"] == 2


def test_second_purchase_stacks_time(client, make_user, paystack):
    token, _, uid = make_user()
    for _ in range(2):
        ref = _start(client, token, "weekly")
        raw = json.dumps({"event": "charge.success", "data": _pay_data(ref, 500_000)}).encode()
        client.post("/billing/webhook", data=raw, headers={"x-paystack-signature": _sign(raw)})
    row = db.one("select extract(day from tier_expires_at - now()) as d from users where id=%s", (uid,))
    assert 13 <= row["d"] <= 14


def test_expired_subscription_falls_back_to_free(client, make_user):
    token, _, uid = make_user()
    db.execute("update users set tier='monthly', tier_expires_at=now() - interval '1 day' where id=%s", (uid,))
    me = client.get("/auth/me", headers=auth(token)).get_json()
    assert me["tier"] == "free" and me["tier_expires"] is None


def test_paystack_outage_does_not_leave_dangling_success(client, make_user, paystack):
    token, *_ = make_user()
    paystack.fail_init = True
    assert client.post("/billing/checkout", headers=auth(token), json={"tier": "weekly"}).status_code == 502
    assert db.one("select status from payments")["status"] == "failed"
