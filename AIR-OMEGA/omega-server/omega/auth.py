"""Accounts: signup → e-mail verification (Resend) → login → sessions. Also password reset."""
from __future__ import annotations

import functools
import logging
import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, g, jsonify, redirect, request

from . import db, emailer, security, usage
from .http import body, client_ip, fail, user_agent
from .plans import effective_tier

log = logging.getLogger("omega.auth")
bp = Blueprint("auth", __name__, url_prefix="/auth")

MAX_CODE_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
# Hash that is verified for unknown accounts so response time doesn't reveal which e-mails exist.
_DUMMY_HASH = security.hash_password("dummy-password-for-timing")


def S():
    return current_app.config["OMEGA"]


def PLANS():
    return current_app.config["PLANS"]


# ── Sessions ────────────────────────────────────────────────────────────────
def create_session(user_id) -> str:
    token = security.new_token()
    db.execute(
        "insert into sessions(user_id, token_hash, user_agent, expires_at) values (%s,%s,%s, now() + make_interval(days => %s))",
        (user_id, security.sha256_hex(token), user_agent(), S().session_ttl_days),
    )
    return token


def _extract_token() -> str:
    h = request.headers.get("Authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    data = request.get_json(silent=True)
    if isinstance(data, dict) and isinstance(data.get("token"), str):
        return data["token"].strip()
    if request.form.get("token"):
        return request.form["token"].strip()
    return ""


def user_for_token(token: str) -> dict | None:
    if not token:
        return None
    row = db.one(
        """select u.*, s.id as session_id, s.last_seen_at as session_seen
           from sessions s join users u on u.id = s.user_id
           where s.token_hash=%s and s.revoked_at is null and s.expires_at > now() and u.status='active'""",
        (security.sha256_hex(token),),
    )
    if row:
        db.execute(
            "update sessions set last_seen_at=now() where id=%s and last_seen_at < now() - interval '5 minutes'",
            (row["session_id"],),
        )
    return row


def require_auth(verified: bool = True):
    """Decorator. Sets g.user. Unverified accounts get 403 + needs_verification."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            user = user_for_token(_extract_token())
            if not user:
                return fail("Please log in.", 401, auth_required=True)
            if verified and not user["email_verified_at"]:
                return fail("Verify your email to continue.", 403, needs_verification=True, email=user["email"])
            g.user = user
            return fn(*a, **kw)
        return wrapper
    return deco


def require_admin(fn):
    @functools.wraps(fn)
    @require_auth()
    def wrapper(*a, **kw):
        if not g.user["is_admin"]:
            return fail("Forbidden.", 403)
        return fn(*a, **kw)
    return wrapper


def user_payload(user: dict, token: str | None = None) -> dict:
    tier = effective_tier(user)
    snap = usage.snapshot(user, PLANS())
    chat = snap.get("chat", {})
    out = {
        "success": True,
        "user_id": str(user["id"]),
        "username": user["username"],
        "email": user["email"],
        "email_verified": bool(user["email_verified_at"]),
        "access_key": user["access_key"],
        "tier": tier,
        "tier_expires": user["tier_expires_at"].isoformat() if tier != "free" and user["tier_expires_at"] else None,
        "questions_remaining": chat.get("remaining", 0),
        "resets_in_seconds": chat.get("resets_in_seconds", 0),
        "usage": snap,
        "is_admin": bool(user["is_admin"]),
    }
    if token:
        out["token"] = token
    return out


# ── E-mail challenges ───────────────────────────────────────────────────────
def _send_challenge(user: dict, purpose: str) -> bool:
    """Create a fresh challenge (invalidating older ones) and e-mail it. Returns sent?"""
    s = S()
    cid = str(uuid.uuid4())
    code = security.new_code()
    link_token = security.new_token()
    with db.transaction() as conn:
        conn.execute(
            "update email_challenges set consumed_at=now() where user_id=%s and purpose=%s and consumed_at is null",
            (user["id"], purpose),
        )
        conn.execute(
            """insert into email_challenges(id, user_id, purpose, code_hash, token_hash, expires_at)
               values (%s,%s,%s,%s,%s, now() + make_interval(mins => %s))""",
            (cid, user["id"], purpose, security.code_hash(_secret(), cid, code),
             security.sha256_hex(link_token), s.verify_code_ttl_minutes),
        )
    if purpose == "verify_email":
        link = f"{s.base_url}/auth/verify-link?token={link_token}"
        return emailer.send_verification(s, user["email"], code, link, s.verify_code_ttl_minutes)
    return emailer.send_password_reset(s, user["email"], code, s.verify_code_ttl_minutes)


def _secret() -> str:
    return S().secret_key or "dev-insecure-secret-change-me"


def _check_code(user: dict, purpose: str, code: str) -> str:
    """Returns 'ok' | 'invalid' | 'expired' | 'locked'. Consumes the challenge on success."""
    code = (code or "").strip()
    with db.transaction() as conn:
        ch = conn.execute(
            """select * from email_challenges
               where user_id=%s and purpose=%s and consumed_at is null
               order by created_at desc limit 1 for update""",
            (user["id"], purpose),
        ).fetchone()
        if not ch:
            return "expired"
        if ch["expires_at"] <= datetime.now(timezone.utc):
            return "expired"
        if ch["attempts"] >= MAX_CODE_ATTEMPTS:
            return "locked"
        expected = security.code_hash(_secret(), str(ch["id"]), code)
        if not (code.isdigit() and len(code) == 6 and security.constant_eq(expected, ch["code_hash"])):
            conn.execute("update email_challenges set attempts = attempts + 1 where id=%s", (ch["id"],))
            return "invalid"
        conn.execute("update email_challenges set consumed_at=now() where id=%s", (ch["id"],))
        return "ok"


def _user_by_email(email: str) -> dict | None:
    return db.one("select * from users where email=%s", (email,))


def _derive_username(email: str) -> str:
    """Friendly default from the e-mail's local part; always valid and unique."""
    import re
    import secrets
    base = re.sub(r"[^A-Za-z0-9_.\-]", "", email.split("@")[0])[:24] or "user"
    candidate = base if len(base) >= 3 else base + "".join(secrets.choice("0123456789") for _ in range(4))
    while db.one("select 1 as x from users where username=%s", (candidate,)):
        candidate = f"{base[:24]}{secrets.randbelow(10_000):04d}"
    return candidate


# ── Routes ──────────────────────────────────────────────────────────────────
@bp.post("/signup")
def signup():
    d = body()
    email = security.normalize_email(d.get("email", ""))
    username = (d.get("username") or "").strip()
    password = d.get("password") or ""

    if security.rate_limited(f"signup:{client_ip()}", 10, 3600):
        return fail("Too many sign-up attempts. Try again later.", 429)
    if not security.valid_email(email):
        return fail("Enter a valid email address.")
    existing = _user_by_email(email)
    if not username:
        username = existing["username"] if existing else _derive_username(email)
    if not security.valid_username(username):
        return fail("Username must be 3–32 characters: letters, numbers, dot, dash, underscore.")
    if (problem := security.password_problem(password)):
        return fail(problem)

    if existing and existing["email_verified_at"]:
        return fail("Email already registered. Try logging in.", 409)
    if db.one("select 1 as x from users where username=%s and email<>%s", (username, email)):
        return fail("Username already taken.", 409)

    if existing:  # unverified earlier attempt: let them restart with the new password
        db.execute("update users set password_hash=%s, username=%s where id=%s",
                   (security.hash_password(password), username, existing["id"]))
        user = _user_by_email(email)
    else:
        user = db.one(
            """insert into users(email, username, password_hash, access_key)
               values (%s,%s,%s,%s) returning *""",
            (email, username, security.hash_password(password), security.new_access_key()),
        )
    sent = _send_challenge(user, "verify_email")
    return jsonify({"success": True, "needs_verification": True, "email": email, "email_sent": sent,
                    "message": "We emailed you a 6-digit code." if sent else
                               "Account created but the email could not be sent. Use “Resend code”."})


@bp.post("/verify-email")
def verify_email():
    d = body()
    email = security.normalize_email(d.get("email", ""))
    if security.rate_limited(f"verify:{client_ip()}", 30, 900):
        return fail("Too many attempts. Wait a few minutes.", 429)
    user = _user_by_email(email)
    if not user:
        return fail("Invalid or expired code.", 400)
    if user["email_verified_at"]:
        token = create_session(user["id"])
        return jsonify(user_payload(user, token))
    result = _check_code(user, "verify_email", d.get("code", ""))
    if result == "locked":
        return fail("Too many wrong codes. Request a new code.", 429)
    if result != "ok":
        return fail("Invalid or expired code.", 400)
    db.execute("update users set email_verified_at=now(), last_login_at=now() where id=%s", (user["id"],))
    user = _user_by_email(email)
    return jsonify(user_payload(user, create_session(user["id"])))


@bp.get("/verify-link")
def verify_link():
    token = request.args.get("token", "")
    row = db.one(
        """select * from email_challenges where token_hash=%s and purpose='verify_email'
           and consumed_at is null and expires_at > now()""",
        (security.sha256_hex(token),),
    )
    if not row:
        return redirect(f"{S().base_url}/?verified=0")
    with db.transaction() as conn:
        conn.execute("update email_challenges set consumed_at=now() where id=%s", (row["id"],))
        conn.execute("update users set email_verified_at=coalesce(email_verified_at, now()) where id=%s", (row["user_id"],))
    return redirect(f"{S().base_url}/?verified=1")


@bp.post("/resend")
def resend():
    """Always answers the same way so it can't be used to discover registered e-mails."""
    d = body()
    email = security.normalize_email(d.get("email", ""))
    purpose = "reset_password" if d.get("purpose") == "reset_password" else "verify_email"
    generic = jsonify({"success": True, "message": "If that address needs a code, a new one is on its way."})
    if not security.valid_email(email) or security.rate_limited(f"resend:{client_ip()}", 10, 3600):
        return generic
    user = _user_by_email(email)
    if not user or (purpose == "verify_email" and user["email_verified_at"]):
        return generic
    recent = db.one(
        "select 1 as x from email_challenges where user_id=%s and purpose=%s and created_at > now() - make_interval(secs => %s)",
        (user["id"], purpose, RESEND_COOLDOWN_SECONDS),
    )
    if not recent:
        _send_challenge(user, purpose)
    return generic


@bp.post("/login")
def login():
    d = body()
    ident = (d.get("identifier") or d.get("email") or d.get("username") or "").strip()
    password = d.get("password") or ""
    if not ident or not password:
        return fail("Enter your email/username and password.")
    if security.rate_limited(f"login:{client_ip()}", 20, 900) or security.rate_limited(f"login-id:{ident.lower()}", 10, 900):
        return fail("Too many login attempts. Try again in 15 minutes.", 429)

    user = db.one(
        "select * from users where email=%s or username=%s or lower(access_key)=%s limit 1",
        (ident, ident, ident.lower()),
    )
    if not user:
        security.verify_password(_DUMMY_HASH, password)
        return fail("Invalid credentials.", 401)
    ok, rehash = security.verify_password(user["password_hash"], password)
    if not ok:
        return fail("Invalid credentials.", 401)
    if user["status"] != "active":
        return fail("This account is suspended. Contact support.", 403)
    if rehash:
        db.execute("update users set password_hash=%s where id=%s", (security.hash_password(password), user["id"]))
    if not user["email_verified_at"]:
        if not db.one("select 1 as x from email_challenges where user_id=%s and purpose='verify_email' and created_at > now() - make_interval(secs => %s)",
                      (user["id"], RESEND_COOLDOWN_SECONDS)):
            _send_challenge(user, "verify_email")
        return fail("Verify your email to continue. We sent you a code.", 403,
                    needs_verification=True, email=user["email"])
    db.execute("update users set last_login_at=now() where id=%s", (user["id"],))
    return jsonify(user_payload(user, create_session(user["id"])))


@bp.get("/me")
@require_auth(verified=False)
def me():
    return jsonify(user_payload(g.user))


@bp.post("/logout")
@require_auth(verified=False)
def logout():
    db.execute("update sessions set revoked_at=now() where id=%s", (g.user["session_id"],))
    return jsonify({"success": True})


@bp.post("/logout-all")
@require_auth(verified=False)
def logout_all():
    db.execute("update sessions set revoked_at=now() where user_id=%s and revoked_at is null", (g.user["id"],))
    return jsonify({"success": True})


@bp.post("/forgot")
def forgot():
    d = body()
    email = security.normalize_email(d.get("email", ""))
    generic = jsonify({"success": True, "message": "If that account exists, a reset code is on its way."})
    if not security.valid_email(email) or security.rate_limited(f"forgot:{client_ip()}", 8, 3600):
        return generic
    user = _user_by_email(email)
    if user and user["email_verified_at"]:
        if not db.one("select 1 as x from email_challenges where user_id=%s and purpose='reset_password' and created_at > now() - make_interval(secs => %s)",
                      (user["id"], RESEND_COOLDOWN_SECONDS)):
            _send_challenge(user, "reset_password")
    return generic


@bp.post("/reset")
def reset():
    d = body()
    email = security.normalize_email(d.get("email", ""))
    new_pw = d.get("new_password") or ""
    if security.rate_limited(f"reset:{client_ip()}", 20, 900):
        return fail("Too many attempts. Wait a few minutes.", 429)
    if (problem := security.password_problem(new_pw)):
        return fail(problem)
    user = _user_by_email(email)
    if not user:
        return fail("Invalid or expired code.")
    result = _check_code(user, "reset_password", d.get("code", ""))
    if result == "locked":
        return fail("Too many wrong codes. Request a new code.", 429)
    if result != "ok":
        return fail("Invalid or expired code.")
    with db.transaction() as conn:
        conn.execute("update users set password_hash=%s, email_verified_at=coalesce(email_verified_at, now()) where id=%s",
                     (security.hash_password(new_pw), user["id"]))
        conn.execute("update sessions set revoked_at=now() where user_id=%s and revoked_at is null", (user["id"],))
    return jsonify({"success": True, "message": "Password updated. Please log in."})


@bp.post("/change-password")
@require_auth()
def change_password():
    d = body()
    ok, _ = security.verify_password(g.user["password_hash"], d.get("current_password") or "")
    if not ok:
        return fail("Current password is incorrect.", 403)
    if (problem := security.password_problem(d.get("new_password") or "")):
        return fail(problem)
    with db.transaction() as conn:
        conn.execute("update users set password_hash=%s where id=%s", (security.hash_password(d["new_password"]), g.user["id"]))
        conn.execute("update sessions set revoked_at=now() where user_id=%s and id<>%s and revoked_at is null",
                     (g.user["id"], g.user["session_id"]))
    return jsonify({"success": True})


@bp.delete("/account")
@require_auth(verified=False)
def delete_account():
    """Right-to-erasure: removes the user and, via ON DELETE CASCADE, every message,
    memory, document, payment record and session they own."""
    ok, _ = security.verify_password(g.user["password_hash"], body().get("password") or "")
    if not ok:
        return fail("Password is incorrect.", 403)
    db.execute("delete from users where id=%s", (g.user["id"],))
    return jsonify({"success": True})


@bp.get("/google/url")
def google_url():
    # The previous build accepted any e-mail address from the browser as proof of identity
    # (account takeover). It has been removed; implement OAuth code flow before enabling.
    return jsonify({"url": None, "error": "Google sign-in is not enabled on this server."})
