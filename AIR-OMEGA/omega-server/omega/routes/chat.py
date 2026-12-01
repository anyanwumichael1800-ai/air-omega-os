"""Chat, streaming chat and conversation management."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from flask import Blueprint, Response, g, jsonify, request, stream_with_context

from .. import db, usage
from ..ai import brain
from ..auth import require_auth
from ..http import body, fail
from ..memory import store
from .common import consume_or_402, svc

bp = Blueprint("chat", __name__)
MAX_MESSAGE_CHARS = 12000
RESUME_WINDOW = timedelta(hours=6)


def _conversation_for(user, conv_id: str | None) -> dict | None:
    """Explicit id → that conversation. No id → resume the latest recent one, else start fresh."""
    if conv_id:
        return store.get_conversation(user["id"], conv_id)
    last = db.one("select * from conversations where user_id=%s and not archived order by updated_at desc limit 1", (user["id"],))
    if last and last["updated_at"] > datetime.now(timezone.utc) - RESUME_WINDOW:
        return last
    return store.create_conversation(user["id"])


def _prepare():
    d = body()
    message = (d.get("message") or "").strip()
    if not message:
        return None, None, None, None, fail("Say something first.")
    if len(message) > MAX_MESSAGE_CHARS:
        return None, None, None, None, fail(f"Message too long (max {MAX_MESSAGE_CHARS} characters).", 413)
    if not svc().llm.available():
        return None, None, None, None, fail("No AI provider is configured on this server.", 503)
    conv = _conversation_for(g.user, d.get("conversation_id"))
    if conv is None:
        return None, None, None, None, fail("Conversation not found.", 404)
    res, deny = consume_or_402("chat")
    if deny:
        return None, None, None, None, deny
    return d, message, conv, res, None


@bp.post("/chat")
@require_auth()
def chat():
    d, message, conv, res, err = _prepare()
    if err:
        return err
    result = brain.chat_once(svc(), g.user, conv, message)
    if result["error"] and not result["reply"]:
        if result["refund"]:
            usage.refund(res.event_id)
        return fail(result["error"], 502)
    snap = usage.snapshot(g.user, svc().plans).get("chat", {})
    return jsonify({"success": True, "reply": result["reply"], "conversation_id": result["conversation_id"],
                    "image_url": result["images"][0] if result["images"] else None, "images": result["images"],
                    "message_id": result.get("message_id"), "model": result.get("model"),
                    "questions_remaining": snap.get("remaining")})


@bp.post("/chat/stream")
@require_auth()
def chat_stream():
    d, message, conv, res, err = _prepare()
    if err:
        return err
    s, user = svc(), g.user

    @stream_with_context
    def gen():
        for ev in brain.run_turn(s, user, conv, message):
            if ev["type"] == "error" and ev.get("refund"):
                usage.refund(res.event_id)
            yield f"data: {json.dumps(ev, default=str)}\n\n"
        yield "data: [DONE]\n\n"

    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})


# ── conversations ───────────────────────────────────────────────────────────
@bp.get("/conversations")
@require_auth()
def conversations():
    rows = store.list_conversations(g.user["id"], limit=min(int(request.args.get("limit", 50)), 200),
                                    offset=int(request.args.get("offset", 0)))
    return jsonify({"success": True, "conversations": [{**r, "id": str(r["id"])} for r in rows]})


@bp.post("/conversations")
@require_auth()
def new_conversation():
    c = store.create_conversation(g.user["id"], body().get("title"))
    return jsonify({"success": True, "conversation_id": str(c["id"])})


@bp.get("/conversations/latest")
@require_auth()
def latest_conversation():
    """Used by the web UI to restore the chat after login."""
    c = db.one("select id, title from conversations where user_id=%s and not archived order by updated_at desc limit 1", (g.user["id"],))
    if not c:
        return jsonify({"success": True, "conversation_id": None, "messages": []})
    msgs = store.list_messages(g.user["id"], c["id"], limit=60)
    return jsonify({"success": True, "conversation_id": str(c["id"]), "title": c["title"],
                    "messages": [{"id": m["id"], "role": m["role"], "content": m["content"]} for m in msgs]})


@bp.get("/conversations/<conv_id>/messages")
@require_auth()
def conversation_messages(conv_id):
    if not store.get_conversation(g.user["id"], conv_id):
        return fail("Conversation not found.", 404)
    before = request.args.get("before")
    msgs = store.list_messages(g.user["id"], conv_id, limit=min(int(request.args.get("limit", 100)), 300),
                               before_id=int(before) if before and before.isdigit() else None)
    return jsonify({"success": True, "messages": [{"id": m["id"], "role": m["role"], "content": m["content"],
                                                  "created_at": m["created_at"].isoformat()} for m in msgs]})


@bp.patch("/conversations/<conv_id>")
@require_auth()
def rename(conv_id):
    title = (body().get("title") or "").strip()
    if not title:
        return fail("Title required.")
    return jsonify({"success": store.rename_conversation(g.user["id"], conv_id, title)})


@bp.delete("/conversations/<conv_id>")
@require_auth()
def delete_conv(conv_id):
    return jsonify({"success": store.delete_conversation(g.user["id"], conv_id)})


@bp.post("/feedback")
@require_auth(verified=False)
def feedback():
    d = body()
    db.execute("insert into feedback(user_id, message_id, reaction, note) values (%s,%s,%s,%s)",
               (g.user["id"], d.get("message_id") if isinstance(d.get("message_id"), int) else None,
                str(d.get("reaction", ""))[:20], str(d.get("note", ""))[:1000]))
    return jsonify({"success": True})
