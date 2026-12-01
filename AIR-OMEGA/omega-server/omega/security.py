"""Password hashing, tokens, codes, validation and DB-backed rate limiting."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import string

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from . import db

_ph = PasswordHasher()  # argon2id with library defaults
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_USER_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,32}$")


# ── Passwords ───────────────────────────────────────────────────────────────
def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(stored: str, pw: str) -> tuple[bool, bool]:
    """Return (ok, needs_rehash). Understands the legacy unsalted-SHA256 format
    so accounts imported from the old users.json get upgraded on first login."""
    if stored.startswith("legacy_sha256$"):
        digest = hashlib.sha256(pw.encode()).hexdigest()
        ok = hmac.compare_digest(stored.split("$", 1)[1], digest)
        return ok, ok
    try:
        _ph.verify(stored, pw)
        return True, _ph.check_needs_rehash(stored)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False


def password_problem(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if len(pw) > 128:
        return "Password is too long (max 128 characters)."
    if pw.isdigit() or pw.lower() in {"password", "12345678", "qwertyui", "password1"}:
        return "Choose a stronger password."
    return None


# ── Identity validation ─────────────────────────────────────────────────────
def normalize_email(e: str) -> str:
    return (e or "").strip().lower()


def valid_email(e: str) -> bool:
    return bool(e) and len(e) <= 254 and bool(_EMAIL_RE.match(e))


def valid_username(u: str) -> bool:
    return bool(_USER_RE.match(u or ""))


# ── Tokens & codes ──────────────────────────────────────────────────────────
def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def code_hash(secret_key: str, challenge_id: str, code: str) -> str:
    """HMAC (not a bare hash): a 6-digit code is trivially brute-forced offline
    if the database leaks, unless it is keyed with a server-side secret."""
    return hmac.new(secret_key.encode(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def new_access_key() -> str:
    chars = string.ascii_uppercase + string.digits
    part = lambda: "".join(secrets.choice(chars) for _ in range(4))  # noqa: E731
    return f"OMEGA-{part()}-{part()}"


def constant_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


# ── Rate limiting (works across every gunicorn worker because it lives in Postgres)
def rate_limited(key: str, limit: int, window_seconds: int) -> bool:
    """Record a hit and report whether `key` has exceeded `limit` hits in the window."""
    with db.transaction() as conn:
        conn.execute("delete from rate_events where ts < now() - interval '1 day' and random() < 0.02")
        row = conn.execute(
            "select count(*) as n from rate_events where key=%s and ts > now() - make_interval(secs => %s)",
            (key, window_seconds),
        ).fetchone()
        if row["n"] >= limit:
            return True
        conn.execute("insert into rate_events(key) values (%s)", (key,))
        return False
