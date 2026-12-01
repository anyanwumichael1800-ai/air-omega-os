"""Tools the assistant can call. Each runs as the authenticated user — nothing here touches the
server's filesystem, shell, screen or mailbox (the old build exposed all of those to the internet)."""
from __future__ import annotations

import ast
import json
import logging
import math
import operator as op
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from .. import usage
from ..memory import store
from . import media, search

log = logging.getLogger("omega.tools")

TOOLS = [
    {"type": "function", "function": {
        "name": "web_search", "description": "Search the web for current information.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "calculate", "description": "Evaluate a maths expression exactly. Supports + - * / // % **, parentheses, sqrt, sin, cos, tan, log, ln, abs, round, pi, e.",
        "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}},
    {"type": "function", "function": {
        "name": "get_datetime", "description": "Current date and time in an IANA timezone, e.g. Africa/Lagos, Europe/London.",
        "parameters": {"type": "object", "properties": {"timezone": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "remember", "description": "Save a durable fact, preference, goal or event about the user to long-term memory.",
        "parameters": {"type": "object", "properties": {
            "content": {"type": "string", "description": "Short third-person statement"},
            "kind": {"type": "string", "enum": list(store.MEMORY_KINDS)},
            "importance": {"type": "number", "description": "0.3 minor … 0.9 critical"}}, "required": ["content"]}}},
    {"type": "function", "function": {
        "name": "recall", "description": "Search long-term memory and past conversations. Returns memory ids.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "forget", "description": "Delete one memory by id (get ids from recall).",
        "parameters": {"type": "object", "properties": {"memory_id": {"type": "string"}}, "required": ["memory_id"]}}},
    {"type": "function", "function": {
        "name": "generate_image", "description": "Create an image from a detailed prompt and show it to the user.",
        "parameters": {"type": "object", "properties": {
            "prompt": {"type": "string"},
            "size": {"type": "string", "enum": ["1024x1024", "1536x1024", "1024x1536"]}}, "required": ["prompt"]}}},
]


@dataclass
class ToolContext:
    svc: object
    user: dict
    conversation_id: str
    events: list = field(default_factory=list)   # extra events for the UI (e.g. generated images)
    used: list = field(default_factory=list)


# ── safe calculator ─────────────────────────────────────────────────────────
_BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.FloorDiv: op.floordiv,
        ast.Mod: op.mod, ast.Pow: op.pow}
_FUN = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log10, "ln": math.log,
        "abs": abs, "round": round}
_CONST = {"pi": math.pi, "e": math.e}


def safe_eval(expr: str) -> float | int:
    if len(expr) > 200:
        raise ValueError("Expression too long")

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 1000 or abs(a) > 1e9 and b > 50):
                raise ValueError("Exponent too large")
            return _BIN[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -ev(n.operand) if isinstance(n.op, ast.USub) else ev(n.operand)
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUN and not n.keywords:
            return _FUN[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("Unsupported expression")

    return ev(ast.parse(expr.replace("^", "**").replace("×", "*").replace("÷", "/"), mode="eval").body)


# ── dispatcher ──────────────────────────────────────────────────────────────
def run_tool(ctx: ToolContext, name: str, args: dict) -> str:
    """Always returns text for the model; never raises."""
    svc, user = ctx.svc, ctx.user
    ctx.used.append(name)
    try:
        if name == "web_search":
            results = search.web_search(svc.settings, str(args.get("query", "")))
            return "<search_results untrusted=\"true\">\n" + search.format_results(results) + "\n</search_results>"

        if name == "calculate":
            val = safe_eval(str(args.get("expression", "")))
            return str(round(val, 12) if isinstance(val, float) else val)

        if name == "get_datetime":
            tz = str(args.get("timezone") or svc.settings.default_timezone)
            return datetime.now(ZoneInfo(tz)).strftime(f"%A, %d %B %Y, %H:%M:%S ({tz})")

        if name == "remember":
            content = str(args.get("content", "")).strip()
            if len(content) < 4:
                return "Nothing to save."
            from ..memory.extractor import _SECRET
            if _SECRET.search(content):
                return "Refused: that looks like a secret (password, key or ID number). Not saved."
            emb = svc.embedder.embed_one(content) if svc.embedder.enabled else None
            _, created = store.add_memory(user["id"], str(args.get("kind", "fact")), content,
                                          float(args.get("importance", 0.7)), emb)
            return "Saved to memory." if created else "Already known — memory strengthened."

        if name == "recall":
            q = str(args.get("query", ""))
            emb = svc.embedder.embed_one(q) if svc.embedder.enabled else None
            mems = store.search_memories(user["id"], q, emb, k=6)
            past = store.search_messages(user["id"], q, emb, k=3, exclude_conversation=None)
            lines = [f"[memory id={m['id']}] ({m['kind']}) {m['content']}" for m in mems]
            lines += [f"[past {p['created_at']:%Y-%m-%d}, {p['role']}] {p['content'][:240]}" for p in past]
            return "\n".join(lines) or "Nothing relevant found in memory."

        if name == "forget":
            ok = store.delete_memory(user["id"], str(args.get("memory_id", "")))
            return "Forgotten." if ok else "No memory with that id."

        if name == "generate_image":
            res = usage.consume(user, svc.plans, "image")
            if not res.ok:
                return f"Image limit reached for now ({res.limit} per 24h on this plan). Tell the user politely."
            try:
                img = media.generate_image(svc, user["id"], str(args.get("prompt", "")), str(args.get("size", "1024x1024")))
            except Exception as e:  # noqa: BLE001
                usage.refund(res.event_id)
                log.warning("Image tool failed: %s", e)
                return "Image generation failed. Apologise briefly and suggest trying again."
            ctx.events.append({"type": "image", "url": img["url"], "prompt": args.get("prompt", "")})
            return "Image generated and already displayed to the user. Do not include any link."

        return f"Unknown tool: {name}"
    except Exception as e:  # noqa: BLE001
        log.warning("Tool %s failed: %s", name, e)
        return f"Tool error: {str(e)[:200]}"


def short(result: str, limit: int = 6000) -> str:
    return result if len(result) <= limit else result[:limit] + "\n…[truncated]"
