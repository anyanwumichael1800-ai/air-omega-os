#!/usr/bin/env python3
"""Import data from the old single-user AIR OMEGA build into Supabase.

    python scripts/import_legacy.py --users users.json --memory memory.json --owner michael

* users.json  → rows in `users` (accounts are marked e-mail-verified; the old unsalted SHA-256
                password hashes are stored in a tagged legacy format and upgraded to argon2id
                the first time each person logs in).
* memory.json → one imported conversation for --owner, so the history is kept and searchable.
                (Run the app afterwards; new chats will build long-term memories automatically.)

Nothing is overwritten: existing e-mails / usernames are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", help="path to legacy users.json")
    ap.add_argument("--memory", help="path to legacy memory.json (list of {role, content})")
    ap.add_argument("--owner", help="username that should own the imported conversation")
    a = ap.parse_args()
    url = os.getenv("DATABASE_URL", "")
    if not url:
        sys.exit("DATABASE_URL is not set.")
    url = url.replace("postgres://", "postgresql://", 1)

    with psycopg.connect(url, row_factory=dict_row, prepare_threshold=None) as conn:
        if a.users:
            data = json.loads(Path(a.users).read_text(encoding="utf-8"))
            added = skipped = 0
            for u in (data.values() if isinstance(data, dict) else data):
                email = (u.get("email") or "").strip().lower()
                if not email or not u.get("password"):
                    skipped += 1
                    continue
                if conn.execute("select 1 from users where email=%s or username=%s", (email, u.get("username"))).fetchone():
                    skipped += 1
                    continue
                conn.execute(
                    """insert into users(email, username, password_hash, access_key, email_verified_at, tier, tier_expires_at, created_at)
                       values (%s,%s,%s,%s, now(), %s, %s, coalesce(%s::timestamptz, now()))""",
                    (email, u["username"], "legacy_sha256$" + u["password"], u.get("access_key") or f"OMEGA-IMP-{added:04d}",
                     u.get("tier") or "free", u.get("tier_expires"), u.get("created_at")))
                added += 1
            conn.commit()
            print(f"users: imported {added}, skipped {skipped}")

        if a.memory:
            if not a.owner:
                sys.exit("--owner is required with --memory")
            owner = conn.execute("select id from users where username=%s", (a.owner,)).fetchone()
            if not owner:
                sys.exit(f"No user named {a.owner!r}. Import users first.")
            items = json.loads(Path(a.memory).read_text(encoding="utf-8"))
            msgs = [(m["role"], m["content"]) for m in items
                    if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"].strip()]
            conv = conn.execute("insert into conversations(user_id, title) values (%s, 'Imported history') returning id", (owner["id"],)).fetchone()
            with conn.cursor() as cur:
                cur.executemany("insert into messages(conversation_id, user_id, role, content) values (%s,%s,%s,%s)",
                                [(conv["id"], owner["id"], r, c) for r, c in msgs])
            conn.commit()
            print(f"memory: imported {len(msgs)} messages into one conversation (full-text searchable immediately; "
                  f"run scripts/backfill_embeddings.py to add semantic search)")


if __name__ == "__main__":
    main()
