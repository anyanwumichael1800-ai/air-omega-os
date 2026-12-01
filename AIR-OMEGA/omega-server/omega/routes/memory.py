"""Long-term memory management and the document knowledge base."""
from __future__ import annotations

import json

from flask import Blueprint, Response, g, jsonify, request

from .. import usage
from ..ai import docs
from ..ai.providers import parse_spec
from ..auth import require_auth
from ..http import body, fail
from ..memory import extractor, store
from .common import consume_or_402, svc

bp = Blueprint("memory", __name__)
MAX_CHUNKS = 400


@bp.get("/memory")
@require_auth()
def list_memories():
    a = request.args
    rows = store.list_memories(g.user["id"], kind=a.get("kind"), q=a.get("q"),
                               limit=min(int(a.get("limit", 100)), 500), offset=int(a.get("offset", 0)))
    return jsonify({"success": True, "memories": [{**r, "id": str(r["id"])} for r in rows], "stats": store.stats(g.user["id"])})


@bp.post("/memory/remember")
@require_auth()
def remember():
    d = body()
    content = (d.get("content") or "").strip()
    if len(content) < 3:
        return fail("Nothing to remember.")
    if extractor._SECRET.search(content):
        return fail("That looks like a password, key or ID number — it won't be stored.")
    emb = svc().embedder.embed_one(content) if svc().embedder.enabled else None
    mid, created = store.add_memory(g.user["id"], d.get("kind", "fact"), content, float(d.get("importance", 0.7)), emb)
    return jsonify({"success": True, "id": mid, "created": created})


@bp.post("/memory/recall")
@require_auth()
def recall():
    d = body()
    q = (d.get("query") or "").strip()
    if not q:
        return fail("Query required.")
    emb = svc().embedder.embed_one(q) if svc().embedder.enabled else None
    rows = store.search_memories(g.user["id"], q, emb, k=min(int(d.get("limit", 8)), 25))
    return jsonify({"success": True, "memories": [{"id": str(r["id"]), "kind": r["kind"], "content": r["content"],
                                                  "importance": r["importance"], "score": round(r["score"], 4)} for r in rows]})


@bp.patch("/memory/<mem_id>")
@require_auth()
def edit(mem_id):
    d = body()
    content = d.get("content")
    emb = svc().embedder.embed_one(content) if content and svc().embedder.enabled else None
    ok = store.update_memory(g.user["id"], mem_id, content=content, importance=d.get("importance"), kind=d.get("kind"), emb=emb)
    return jsonify({"success": ok}) if ok else fail("Memory not found.", 404)


@bp.delete("/memory/<mem_id>")
@require_auth()
def delete(mem_id):
    return jsonify({"success": True}) if store.delete_memory(g.user["id"], mem_id) else fail("Memory not found.", 404)


@bp.delete("/memory")
@require_auth()
def forget_all():
    if request.args.get("confirm") != "yes" and body().get("confirm") != "yes":
        return fail("Add confirm=yes to erase ALL memories, conversations and documents.", 400)
    return jsonify({"success": True, "deleted": store.forget_everything(g.user["id"])})


@bp.get("/memory/export")
@require_auth()
def export():
    data = json.dumps(store.export_all(g.user["id"]), default=str, indent=2, ensure_ascii=False)
    return Response(data, mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=omega-memory-export.json"})


# ── documents (knowledge base) ──────────────────────────────────────────────
@bp.post("/upload/document")
@require_auth()
def upload_document():
    f = request.files.get("file")
    if not f or not f.filename:
        return fail("No file provided.")
    res, deny = consume_or_402("upload")
    if deny:
        return deny
    try:
        text = docs.extract_text(f.filename, f.read())
    except ValueError as e:
        usage.refund(res.event_id)
        return fail(str(e), 415)
    except Exception:  # noqa: BLE001 — corrupt PDF/DOCX etc.
        usage.refund(res.event_id)
        return fail("Could not read that file.", 422)
    text = text.replace("\x00", "").strip()
    if len(text) < 20:
        usage.refund(res.event_id)
        return fail("No readable text found in that file.", 422)
    chunks = store.chunk_text(text)[:MAX_CHUNKS]
    s = svc()
    vecs = s.embedder.embed(chunks) if s.embedder.enabled else None
    doc_id = store.add_document(g.user["id"], f.filename, f.mimetype, chunks, vecs)
    summary = ""
    try:
        summary = s.llm.complete(
            [{"role": "system", "content": "Summarise this document in 4-6 sentences, then list 3 questions the user could ask about it."},
             {"role": "user", "content": text[:12000]}], spec=parse_spec(s.settings.utility_model), max_tokens=450)
    except Exception:  # noqa: BLE001
        summary = f"I've read **{f.filename}** ({len(chunks)} sections). Ask me anything about it!"
    return jsonify({"success": True, "document_id": doc_id, "filename": f.filename, "chunks": len(chunks),
                    "truncated": len(store.chunk_text(text)) > MAX_CHUNKS, "summary": summary})


@bp.get("/documents")
@require_auth()
def documents():
    return jsonify({"success": True, "documents": [{**d, "id": str(d["id"])} for d in store.list_documents(g.user["id"])]})


@bp.delete("/documents/<doc_id>")
@require_auth()
def delete_document(doc_id):
    return jsonify({"success": True}) if store.delete_document(g.user["id"], doc_id) else fail("Document not found.", 404)
