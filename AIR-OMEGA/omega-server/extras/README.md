# Extras — NOT part of the hardened, tested release

These were carried over from the original project so nothing is lost. They are **not** wired into the server, **not** covered by the
test suite, and **must be hardened before you sell or expose them**.

## `eduai/` — multi-role educational AI platform (separate product)
* Verified: its SQLAlchemy models create all 31 tables cleanly on Postgres, so it can use Supabase:
  `EDUAI_DATABASE_URL=postgresql+psycopg://…` (add `psycopg[binary]` and `sqlalchemy` to its requirements).
* Needs before production: its own auth stores **unsalted SHA-256 passwords** and a **JSON token file** (`.eduai_tokens.json`, removed from this
  copy) → port it to `omega/auth.py` sessions + argon2id; it imports via `from app.…` path hacks; no Paystack integration yet.
* The previous token file contained real session tokens — treat any token from the old build as compromised.

## `chrome-extension/` — companion browser extension
Talks to the old unauthenticated `/api/chat`. Update it to send `Authorization: Bearer <token>` to `/chat` before use.

## What is deliberately *not* here
The Windows desktop assistant (agents, screen/webcam/system tools, voice loop), the video studio / dubbing pipelines and the old
`config.py` (contains live keys). They remain in your original zip; they cannot run safely on a multi-user server.
