from datetime import datetime, timedelta, timezone

from conftest import auth
from omega import db


def test_signup_sends_code_and_blocks_login_until_verified(client, outbox):
    r = client.post("/auth/signup", json={"email": "Ada@Example.com", "password": "Str0ng-pass!", "username": "ada"})
    d = r.get_json()
    assert r.status_code == 200 and d["needs_verification"] and d["email_sent"]
    assert "token" not in d                                   # no session before verification
    assert outbox.sent[-1]["to"] == ["ada@example.com"]       # normalised
    assert "verification code" in outbox.sent[-1]["subject"]

    r = client.post("/auth/login", json={"identifier": "ada", "password": "Str0ng-pass!"})
    assert r.status_code == 403 and r.get_json()["needs_verification"]

    r = client.post("/auth/verify-email", json={"email": "ada@example.com", "code": outbox.last_code()})
    d = r.get_json()
    assert r.status_code == 200 and d["email_verified"] and d["token"]
    me = client.get("/auth/me", headers=auth(d["token"])).get_json()
    assert me["username"] == "ada" and me["tier"] == "free" and me["questions_remaining"] == 15


def test_wrong_code_locks_after_five_attempts(client, outbox):
    client.post("/auth/signup", json={"email": "b@example.com", "password": "Str0ng-pass!"})
    real = outbox.last_code()
    wrong = "000000" if real != "000000" else "111111"
    for _ in range(5):
        assert client.post("/auth/verify-email", json={"email": "b@example.com", "code": wrong}).status_code == 400
    # even the CORRECT code is refused once locked
    r = client.post("/auth/verify-email", json={"email": "b@example.com", "code": real})
    assert r.status_code == 429


def test_expired_code_is_rejected(client, outbox):
    client.post("/auth/signup", json={"email": "c@example.com", "password": "Str0ng-pass!"})
    db.execute("update email_challenges set expires_at = now() - interval '1 minute'")
    r = client.post("/auth/verify-email", json={"email": "c@example.com", "code": outbox.last_code()})
    assert r.status_code == 400


def test_verify_link_marks_email_verified(client, outbox):
    client.post("/auth/signup", json={"email": "d@example.com", "password": "Str0ng-pass!"})
    r = client.get(outbox.last_link().replace("http://localhost:5000", ""))
    assert r.status_code == 302 and r.headers["Location"].endswith("/?verified=1")
    assert client.post("/auth/login", json={"identifier": "d@example.com", "password": "Str0ng-pass!"}).status_code == 200


def test_duplicate_email_and_weak_password(client, make_user):
    make_user("dup@example.com")
    r = client.post("/auth/signup", json={"email": "dup@example.com", "password": "Str0ng-pass!"})
    assert r.status_code == 409
    assert client.post("/auth/signup", json={"email": "x@example.com", "password": "12345678"}).status_code == 400
    assert client.post("/auth/signup", json={"email": "not-an-email", "password": "Str0ng-pass!"}).status_code == 400


def test_login_by_email_username_and_access_key(client, make_user):
    token, email, _ = make_user("e@example.com", username="eve")
    key = client.get("/auth/me", headers=auth(token)).get_json()["access_key"]
    for ident in ("e@example.com", "EVE", key.lower()):
        r = client.post("/auth/login", json={"identifier": ident, "password": "Str0ng-pass!"})
        assert r.status_code == 200, ident
    assert client.post("/auth/login", json={"identifier": "eve", "password": "wrong-pass"}).status_code == 401
    assert client.post("/auth/login", json={"identifier": "ghost", "password": "wrong-pass"}).status_code == 401


def test_login_is_rate_limited(client, make_user):
    make_user("f@example.com", username="fay")
    codes = [client.post("/auth/login", json={"identifier": "fay", "password": "bad-password"}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10 and 429 in codes[10:]


def test_logout_and_session_revocation(client, make_user):
    token, *_ = make_user()
    assert client.get("/auth/me", headers=auth(token)).status_code == 200
    client.post("/auth/logout", headers=auth(token))
    assert client.get("/auth/me", headers=auth(token)).status_code == 401


def test_password_reset_flow_revokes_sessions(client, make_user, outbox):
    token, email, _ = make_user("g@example.com")
    assert client.post("/auth/forgot", json={"email": email}).status_code == 200
    code = outbox.last_code()
    r = client.post("/auth/reset", json={"email": email, "code": code, "new_password": "N3w-strong-pass"})
    assert r.status_code == 200
    assert client.get("/auth/me", headers=auth(token)).status_code == 401           # old session dead
    assert client.post("/auth/login", json={"identifier": email, "password": "N3w-strong-pass"}).status_code == 200
    assert client.post("/auth/login", json={"identifier": email, "password": "Str0ng-pass!"}).status_code == 401


def test_forgot_does_not_reveal_whether_email_exists(client, outbox):
    r = client.post("/auth/forgot", json={"email": "nobody@example.com"})
    assert r.status_code == 200 and outbox.sent == []


def test_legacy_sha256_hash_upgrades_on_login(client, make_user):
    import hashlib
    token, email, uid = make_user("h@example.com", username="hal")
    db.execute("update users set password_hash=%s where id=%s",
               ("legacy_sha256$" + hashlib.sha256(b"Old-pass-123").hexdigest(), uid))
    assert client.post("/auth/login", json={"identifier": "hal", "password": "Old-pass-123"}).status_code == 200
    assert db.one("select password_hash from users where id=%s", (uid,))["password_hash"].startswith("$argon2id$")


def test_delete_account_erases_everything(client, make_user):
    token, _, uid = make_user("i@example.com", username="ivy")
    r = client.delete("/auth/account", headers=auth(token), json={"password": "wrong"})
    assert r.status_code == 403
    r = client.delete("/auth/account", headers=auth(token), json={"password": "Str0ng-pass!"})
    assert r.status_code == 200
    assert db.one("select 1 as x from users where id=%s", (uid,)) is None
    assert db.one("select 1 as x from sessions where user_id=%s", (uid,)) is None


def test_token_in_json_body_still_works_for_legacy_ui(client, make_user):
    token, *_ = make_user()
    r = client.post("/auth/logout-all", json={"token": token})
    assert r.status_code == 200
