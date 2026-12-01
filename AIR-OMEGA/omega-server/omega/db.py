"""Postgres access (Supabase). One pooled connection layer, parameterised SQL only."""
from __future__ import annotations

import contextlib
import logging
from typing import Any, Iterator, Sequence

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

log = logging.getLogger("omega.db")
_pool: ConnectionPool | None = None


def init_pool(database_url: str, max_size: int = 10) -> ConnectionPool:
    """Create the pool. `prepare_threshold=None` keeps us compatible with
    Supabase's pgBouncer (transaction-mode, port 6543) which forbids
    server-side prepared statements."""
    global _pool
    if _pool is not None:
        return _pool
    _pool = ConnectionPool(
        conninfo=database_url,
        min_size=1,
        max_size=max_size,
        kwargs={"row_factory": dict_row, "prepare_threshold": None, "autocommit": False},
        open=False,
        timeout=15,
        max_lifetime=1800,
        check=ConnectionPool.check_connection,
    )
    _pool.open(wait=True, timeout=20)
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def pool() -> ConnectionPool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialised")
    return _pool


@contextlib.contextmanager
def transaction() -> Iterator[psycopg.Connection]:
    """`with transaction() as conn:` — commits on success, rolls back on error."""
    with pool().connection() as conn:
        yield conn  # pool's context manager commits/rolls back


def query(sql: str, params: Sequence[Any] | dict | None = None) -> list[dict]:
    with pool().connection() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def one(sql: str, params: Sequence[Any] | dict | None = None) -> dict | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: Sequence[Any] | dict | None = None) -> int:
    with pool().connection() as conn:
        return conn.execute(sql, params).rowcount


def vec(embedding: Sequence[float] | None) -> str | None:
    """pgvector text literal; pass as a parameter and cast with ::vector in SQL."""
    if embedding is None:
        return None
    return "[" + ",".join(f"{x:.7g}" for x in embedding) + "]"


def ping() -> bool:
    try:
        return one("select 1 as ok") == {"ok": 1}
    except Exception:  # noqa: BLE001
        log.exception("DB ping failed")
        return False
