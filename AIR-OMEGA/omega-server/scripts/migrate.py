#!/usr/bin/env python3
"""Apply SQL files in supabase/migrations/ to DATABASE_URL, once each, in order.

    python scripts/migrate.py

Safe to re-run. Records applied files in the `schema_migrations` table.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).resolve().parent.parent / "supabase" / "migrations"


def apply_migrations(database_url: str, verbose: bool = True) -> list[str]:
    applied: list[str] = []
    with psycopg.connect(database_url, autocommit=True, prepare_threshold=None) as conn:
        conn.execute("create table if not exists schema_migrations (name text primary key, applied_at timestamptz not null default now())")
        done = {r[0] for r in conn.execute("select name from schema_migrations").fetchall()}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name in done:
                continue
            if verbose:
                print(f"→ applying {path.name}")
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("insert into schema_migrations(name) values (%s)", (path.name,))
            applied.append(path.name)
    if verbose:
        print("✓ up to date" if not applied else f"✓ applied {len(applied)} migration(s)")
    return applied


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    url = os.getenv("DATABASE_URL", "")
    if not url:
        sys.exit("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    apply_migrations(url)
