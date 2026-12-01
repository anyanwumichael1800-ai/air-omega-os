"""One conversational turn: context → model (with tools) → streamed reply → persistence → memory."""
from __future__ import annotations

import json
import logging
from typing import Iterator

from .. import usage  # noqa: F401  (re-exported for callers)
from ..memory import extractor, recall, store
from . import prompts, tools
from .providers import AllModelsFailed

log = logging.getLogger("omega.brain")
MAX_TOOL_ROUNDS = 4


def _title_from(text: str) -> str:
    t = " ".join(text.split())
    return (t[:60] + "…") if len(t) > 60 else (t or "New conversation")


def run_turn(svc, user: dict, conversation: dict, message: str, *, image_data_url: str | None = None,
             temperature: float | None = 0.7) -> Iterator[dict]:
    """Yields UI events: start, delta, tool, image, done | error. Persists everything."""
    s = svc.settings
    uid = user["id"]
    conv_id = str(conversation["id"])

    ctx = recall.build_context(svc, uid, conversation, message)
    user_msg_id = store.add_message(conv_id, uid, "user", message, {"image": bool(image_data_url)} if image_data_url else None)
    if conversation.get("title") in (None, "", "New conversation"):
        store.rename_conversation(uid, conv_id, _title_from(message))

    system = prompts.build_system_prompt(tz_name=s.default_timezone, city=s.default_city,
                                         memory_block=recall.render_memory_block(ctx, s.memory_context_tokens))
    user_content = ([{"type": "text", "text": message}, {"type": "image_url", "image_url": {"url": image_data_url}}]
                    if image_data_url else message)
    msgs: list[dict] = [{"role": "system", "content": system}, *ctx.history, {"role": "user", "content": user_content}]

    tctx = tools.ToolContext(svc=svc, user=user, conversation_id=conv_id)
    yield {"type": "start", "conversation_id": conv_id}

    reply_parts: list[str] = []
    model_used = ""
    try:
        for round_no in range(MAX_TOOL_ROUNDS + 1):
            allow_tools = round_no < MAX_TOOL_ROUNDS
            calls = None
            round_text: list[str] = []
            if round_no and reply_parts:
                reply_parts.append("\n\n")
                yield {"type": "delta", "text": "\n\n"}
            for ev in svc.llm.stream(msgs, tools=tools.TOOLS if allow_tools else None, temperature=temperature):
                if ev["type"] == "model":
                    model_used = ev["model"]
                elif ev["type"] == "text":
                    reply_parts.append(ev["text"])
                    round_text.append(ev["text"])
                    yield {"type": "delta", "text": ev["text"]}
                elif ev["type"] == "tool_calls":
                    calls = ev["calls"]
            if not calls:
                break
            msgs.append({"role": "assistant", "content": "".join(round_text) or None,
                         "tool_calls": [{"id": c["id"], "type": "function",
                                         "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}} for c in calls]})
            for c in calls:
                yield {"type": "tool", "name": c["name"], "status": "running"}
                result = tools.short(tools.run_tool(tctx, c["name"], c["arguments"]))
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": result})
                while tctx.events:
                    yield tctx.events.pop(0)
    except AllModelsFailed as e:
        log.error("All models failed: %s", e)
        yield {"type": "error", "error": "The AI service is unavailable right now. Please try again in a moment.", "refund": True}
        return
    except Exception as e:  # noqa: BLE001
        log.exception("Turn failed")
        partial = "".join(reply_parts).strip()
        if not partial:
            yield {"type": "error", "error": "Something went wrong while generating the reply.", "refund": True}
            return
        yield {"type": "error", "error": "The reply was cut short.", "refund": False}

    reply = "".join(reply_parts).strip() or "I couldn't produce an answer. Please try rephrasing."
    meta = {"model": model_used, "tools": tctx.used}
    asst_id = store.add_message(conv_id, uid, "assistant", reply, meta)
    svc.background(post_turn, svc, uid, conv_id, user_msg_id, asst_id, message, reply)
    yield {"type": "done", "message_id": asst_id, "reply": reply, "model": model_used, "conversation_id": conv_id}


def post_turn(svc, user_id, conv_id, user_msg_id, asst_id, user_text, reply) -> None:
    """Background: embed both messages, extract long-term memories, fold old turns into a summary."""
    if svc.embedder.enabled:
        vecs = svc.embedder.embed([user_text, reply])
        if vecs:
            store.set_message_embedding(user_msg_id, vecs[0])
            store.set_message_embedding(asst_id, vecs[1])
    extractor.extract_memories(svc, user_id, user_text, reply, user_msg_id)
    extractor.maybe_summarize(svc, user_id, conv_id)


def chat_once(svc, user, conversation, message, **kw) -> dict:
    """Non-streaming convenience wrapper used by /chat."""
    out = {"reply": "", "images": [], "conversation_id": str(conversation["id"]), "error": None, "refund": False}
    for ev in run_turn(svc, user, conversation, message, **kw):
        if ev["type"] == "done":
            out["reply"], out["model"], out["message_id"] = ev["reply"], ev["model"], ev["message_id"]
        elif ev["type"] == "image":
            out["images"].append(ev["url"])
        elif ev["type"] == "error":
            out["error"], out["refund"] = ev["error"], ev.get("refund", False)
    return out
