"""All persistence for conversations, messages, long-term memories and document chunks.
Every function takes user_id and scopes its SQL to it — there is no cross-user path."""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

import psycopg

from .. import db

_WORD = re.compile(r"[A-Za-z0-9\u00C0-\uFFFF]{3,}")
_STOP = set("""the and for are but not you your with that this have has had was were what when where who why how
can could would should will just about from they them then than there their been being into out our its it's
i'm i've don't does did doing done any some more most other such only own same too very also get got want need
please tell give make let know think like say said""".split())

MEMORY_KINDS = ("fact", "preference", "event", "person", "goal", "skill", "note")


# ── helpers ─────────────────────────────────────────────────────────────────
def tsquery(text: str, limit: int = 12) -> str | None:
    """OR-joined, sanitised tsquery string (only alphanumerics reach to_tsquery)."""
    seen, terms = set(), []
    for w in _WORD.findall((text or "").lower()):
        if w in _STOP or w in seen:
            continue
        seen.add(w)
        terms.append(w)
        if len(terms) >= limit:
            break
    return " | ".join(terms) if terms else None


def _tune(conn) -> None:
    try:
        with conn.transaction():
            conn.execute("set local hnsw.iterative_scan = relaxed_order")  # pgvector >= 0.8 (Supabase)
    except psycopg.Error:
        pass
    conn.execute("set local hnsw.ef_search = 100")


def hybrid_search(table: str, cols: str, user_id, qtext: str, qemb, k: int,
                  where: str = "", params: tuple = (), min_sim: float = 0.2) -> list[dict]:
    """Vector + full-text candidates merged with reciprocal-rank fusion.
    `table`/`cols`/`where` are code constants, never user input."""
    ranks: dict[Any, dict] = {}
    with db.transaction() as conn:
        if qemb is not None:
            _tune(conn)
            q = db.vec(qemb)
            rows = conn.execute(
                f"""select {cols}, 1 - (embedding <=> %s::vector) as sim from {table}
                    where user_id=%s and embedding is not null {where}
                    order by embedding <=> %s::vector limit %s""",
                (q, user_id, *params, q, k * 4)).fetchall()
            for i, r in enumerate(x for x in rows if x["sim"] >= min_sim):
                ranks[r["id"]] = {**r, "rrf": 1 / (60 + i), "fts_rank": None}
        tq = tsquery(qtext)
        if tq:
            rows = conn.execute(
                f"""select {cols}, ts_rank_cd(fts, to_tsquery('simple', %s)) as fr from {table}
                    where user_id=%s and fts @@ to_tsquery('simple', %s) {where}
                    order by fr desc limit %s""",
                (tq, user_id, tq, *params, k * 4)).fetchall()
            for i, r in enumerate(rows):
                add = 1 / (60 + i)
                if r["id"] in ranks:
                    ranks[r["id"]]["rrf"] += add
                    ranks[r["id"]]["fts_rank"] = r["fr"]
                else:
                    ranks[r["id"]] = {**r, "sim": None, "rrf": add, "fts_rank": r["fr"]}
                    ranks[r["id"]].pop("fr", None)
    return sorted(ranks.values(), key=lambda r: r["rrf"], reverse=True)


# ── conversations & messages ────────────────────────────────────────────────
def create_conversation(user_id, title: str | None = None) -> dict:
    return db.one("insert into conversations(user_id, title) values (%s,%s) returning *",
                  (user_id, (title or "New conversation")[:80]))


def get_conversation(user_id, conv_id) -> dict | None:
    try:
        return db.one("select * from conversations where id=%s and user_id=%s", (conv_id, user_id))
    except psycopg.errors.InvalidTextRepresentation:
        return None


def list_conversations(user_id, limit: int = 50, offset: int = 0) -> list[dict]:
    return db.query(
        """select c.id, c.title, c.updated_at, c.created_at,
                  (select count(*) from messages m where m.conversation_id=c.id) as messages
           from conversations c where c.user_id=%s and not c.archived
           order by c.updated_at desc limit %s offset %s""", (user_id, limit, offset))


def rename_conversation(user_id, conv_id, title: str) -> bool:
    return db.execute("update conversations set title=%s where id=%s and user_id=%s",
                      (title[:80], conv_id, user_id)) > 0


def delete_conversation(user_id, conv_id) -> bool:
    return db.execute("delete from conversations where id=%s and user_id=%s", (conv_id, user_id)) > 0


def add_message(conversation_id, user_id, role: str, content: str, meta: dict | None = None) -> int:
    from psycopg.types.json import Jsonb
    with db.transaction() as conn:
        mid = conn.execute(
            "insert into messages(conversation_id, user_id, role, content, meta) values (%s,%s,%s,%s,%s) returning id",
            (conversation_id, user_id, role, content, Jsonb(meta or {}))).fetchone()["id"]
        conn.execute("update conversations set updated_at=now() where id=%s", (conversation_id,))
    return mid


def set_message_embedding(message_id: int, emb) -> None:
    db.execute("update messages set embedding=%s::vector where id=%s", (db.vec(emb), message_id))


def recent_messages(conversation_id, limit: int = 40, after_id: int = 0) -> list[dict]:
    rows = db.query(
        """select id, role, content, created_at from (
             select id, role, content, created_at from messages
             where conversation_id=%s and id > %s and role in ('user','assistant')
             order by id desc limit %s) t order by id""", (conversation_id, after_id, limit))
    return rows


def list_messages(user_id, conv_id, limit: int = 100, before_id: int | None = None) -> list[dict]:
    return db.query(
        """select id, role, content, meta, created_at from (
             select id, role, content, meta, created_at from messages
             where user_id=%s and conversation_id=%s and role in ('user','assistant')
               and (%s::bigint is null or id < %s::bigint)
             order by id desc limit %s) t order by id""", (user_id, conv_id, before_id, before_id, limit))


def search_messages(user_id, qtext, qemb, k: int = 4, exclude_conversation=None) -> list[dict]:
    where, params = "and role in ('user','assistant')", ()
    if exclude_conversation:
        where += " and conversation_id <> %s"
        params = (exclude_conversation,)
    rows = hybrid_search("messages", "id, conversation_id, role, content, created_at", user_id, qtext, qemb,
                         k, where, params, min_sim=0.3)
    return rows[:k]


# ── long-term memories ──────────────────────────────────────────────────────
def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def add_memory(user_id, kind: str, content: str, importance: float = 0.5, emb=None,
               source_message_id: int | None = None, dedupe_sim: float = 0.93) -> tuple[str, bool]:
    """Insert a memory unless a near-identical one exists (then strengthen that one).
    Returns (memory_id, created)."""
    kind = kind if kind in MEMORY_KINDS else "fact"
    content = content.strip()[:1000]
    importance = min(1.0, max(0.0, float(importance)))
    with db.transaction() as conn:
        dup = None
        if emb is not None:
            dup = conn.execute(
                """select id, importance, 1 - (embedding <=> %s::vector) as sim from memories
                   where user_id=%s and embedding is not null order by embedding <=> %s::vector limit 1""",
                (db.vec(emb), user_id, db.vec(emb))).fetchone()
            if dup and dup["sim"] < dedupe_sim:
                dup = None
        if dup is None:
            row = conn.execute("select id, importance from memories where user_id=%s and lower(regexp_replace(content,'[^A-Za-z0-9 ]','','g'))=%s",
                               (user_id, _norm(content))).fetchone()
            dup = row
        if dup:
            conn.execute("update memories set importance=greatest(importance, %s), updated_at=now() where id=%s",
                         (importance, dup["id"]))
            return str(dup["id"]), False
        row = conn.execute(
            """insert into memories(user_id, kind, content, importance, embedding, source_message_id)
               values (%s,%s,%s,%s,%s::vector,%s) returning id""",
            (user_id, kind, content, importance, db.vec(emb), source_message_id)).fetchone()
        return str(row["id"]), True


def update_memory(user_id, mem_id, *, content=None, importance=None, kind=None, emb=None) -> bool:
    sets, params = [], []
    if content is not None:
        sets += ["content=%s", "embedding=%s::vector"]
        params += [content.strip()[:1000], db.vec(emb)]
    if importance is not None:
        sets.append("importance=%s")
        params.append(min(1.0, max(0.0, float(importance))))
    if kind in MEMORY_KINDS:
        sets.append("kind=%s")
        params.append(kind)
    if not sets:
        return False
    try:
        return db.execute(f"update memories set {', '.join(sets)}, updated_at=now() where id=%s and user_id=%s",
                          (*params, mem_id, user_id)) > 0
    except psycopg.errors.InvalidTextRepresentation:
        return False


def delete_memory(user_id, mem_id) -> bool:
    try:
        return db.execute("delete from memories where id=%s and user_id=%s", (mem_id, user_id)) > 0
    except psycopg.errors.InvalidTextRepresentation:
        return False


def list_memories(user_id, kind: str | None = None, q: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
    where, params = ["user_id=%s"], [user_id]
    if kind in MEMORY_KINDS:
        where.append("kind=%s"); params.append(kind)
    if q:
        where.append("content ilike %s"); params.append(f"%{q[:100]}%")
    return db.query(
        f"""select id, kind, content, importance, access_count, created_at, updated_at from memories
            where {' and '.join(where)} order by importance desc, updated_at desc limit %s offset %s""",
        (*params, limit, offset))


def core_memories(user_id, limit: int = 10, min_importance: float = 0.8) -> list[dict]:
    return db.query(
        """select id, kind, content, importance, created_at from memories
           where user_id=%s and importance >= %s order by importance desc, updated_at desc limit %s""",
        (user_id, min_importance, limit))


def search_memories(user_id, qtext, qemb, k: int = 8) -> list[dict]:
    rows = hybrid_search("memories", "id, kind, content, importance, created_at, updated_at", user_id, qtext, qemb, k)
    now = datetime.now(timezone.utc)
    for r in rows:
        age_days = max(0.0, (now - r["updated_at"]).total_seconds() / 86400)
        recency = math.exp(-age_days / 180)
        r["score"] = r["rrf"] * (0.70 + 0.20 * r["importance"] + 0.10 * recency)
    return sorted(rows, key=lambda r: r["score"], reverse=True)[:k]


def touch_memories(ids: list) -> None:
    if ids:
        db.execute("update memories set access_count=access_count+1, last_accessed_at=now() where id = any(%s::uuid[])",
                   ([str(i) for i in ids],))


def stats(user_id) -> dict:
    r = db.one("""select (select count(*) from memories where user_id=%(u)s) as memories,
                         (select count(*) from messages where user_id=%(u)s) as messages,
                         (select count(*) from conversations where user_id=%(u)s) as conversations,
                         (select count(*) from documents where user_id=%(u)s) as documents,
                         (select count(*) from document_chunks where user_id=%(u)s) as chunks""", {"u": user_id})
    return {k: int(v) for k, v in r.items()}


# ── knowledge base ──────────────────────────────────────────────────────────
def add_document(user_id, filename: str, mime: str | None, chunks: list[str], embeddings) -> str:
    with db.transaction() as conn:
        doc = conn.execute("insert into documents(user_id, filename, mime, chars) values (%s,%s,%s,%s) returning id",
                           (user_id, filename[:200], mime, sum(len(c) for c in chunks))).fetchone()
        for i, text in enumerate(chunks):
            emb = embeddings[i] if embeddings else None
            conn.execute(
                "insert into document_chunks(document_id, user_id, chunk_index, content, embedding) values (%s,%s,%s,%s,%s::vector)",
                (doc["id"], user_id, i, text, db.vec(emb)))
    return str(doc["id"])


def list_documents(user_id) -> list[dict]:
    return db.query("""select d.id, d.filename, d.mime, d.chars, d.created_at,
                              (select count(*) from document_chunks c where c.document_id=d.id) as chunks
                       from documents d where d.user_id=%s order by d.created_at desc""", (user_id,))


def delete_document(user_id, doc_id) -> bool:
    try:
        return db.execute("delete from documents where id=%s and user_id=%s", (doc_id, user_id)) > 0
    except psycopg.errors.InvalidTextRepresentation:
        return False


def search_chunks(user_id, qtext, qemb, k: int = 3) -> list[dict]:
    rows = hybrid_search("document_chunks", "id, document_id, chunk_index, content", user_id, qtext, qemb, k, min_sim=0.25)[:k]
    if rows:
        names = {str(r["id"]): r["filename"] for r in db.query(
            "select id, filename from documents where id = any(%s::uuid[])", ([str(r["document_id"]) for r in rows],))}
        for r in rows:
            r["filename"] = names.get(str(r["document_id"]), "document")
    return rows


def chunk_text(text: str, size: int = 1800, overlap: int = 250) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    if len(text) <= size:
        return [text] if text else []
    chunks, i = [], 0
    while i < len(text):
        end = min(len(text), i + size)
        if end < len(text):  # prefer to cut at a paragraph / sentence boundary
            cut = max(text.rfind("\n\n", i, end), text.rfind(". ", i, end))
            if cut > i + size // 2:
                end = cut + 1
        chunks.append(text[i:end].strip())
        if end >= len(text):
            break
        i = max(end - overlap, i + 1)
    return [c for c in chunks if c]


# ── export / erase ──────────────────────────────────────────────────────────
def export_all(user_id) -> dict:
    return {
        "memories": db.query("select id, kind, content, importance, created_at from memories where user_id=%s order by created_at", (user_id,)),
        "conversations": [
            {**c, "messages": db.query("select role, content, created_at from messages where conversation_id=%s order by id", (c["id"],))}
            for c in db.query("select id, title, summary, created_at from conversations where user_id=%s order by created_at", (user_id,))],
        "documents": db.query("select id, filename, created_at from documents where user_id=%s", (user_id,)),
    }


def forget_everything(user_id) -> dict:
    with db.transaction() as conn:
        n = {t: conn.execute(f"delete from {t} where user_id=%s", (user_id,)).rowcount
             for t in ("memories", "conversations", "documents")}
    return n
