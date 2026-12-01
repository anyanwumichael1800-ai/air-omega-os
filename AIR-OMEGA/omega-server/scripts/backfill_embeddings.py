#!/usr/bin/env python3
"""Add semantic-search vectors to messages that don't have one yet (e.g. after import_legacy.py).

    python scripts/backfill_embeddings.py            # all users
    python scripts/backfill_embeddings.py --limit 5000
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()
from omega import db  # noqa: E402
from omega.config import load_settings  # noqa: E402
from omega.memory.embeddings import Embedder  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="stop after N messages (0 = all)")
    ap.add_argument("--batch", type=int, default=64)
    a = ap.parse_args()
    s = load_settings()
    emb = Embedder(s)
    if not emb.enabled:
        sys.exit("Embeddings are disabled (set EMBEDDING_PROVIDER=openai and OPENAI_API_KEY).")
    db.init_pool(s.database_url, 2)
    done = 0
    while True:
        rows = db.query("select id, content from messages where embedding is null and role in ('user','assistant') order by id limit %s", (a.batch,))
        if not rows or (a.limit and done >= a.limit):
            break
        vecs = emb.embed([r["content"] for r in rows])
        if not vecs:
            sys.exit("Embedding provider failed; try again later.")
        with db.transaction() as conn:
            for r, v in zip(rows, vecs):
                conn.execute("update messages set embedding=%s::vector where id=%s", (db.vec(v), r["id"]))
        done += len(rows)
        print(f"embedded {done}", flush=True)
    print(f"✓ finished — {done} messages embedded")


if __name__ == "__main__":
    main()
