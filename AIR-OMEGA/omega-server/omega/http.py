"""Small Flask helpers shared by every blueprint."""
from __future__ import annotations

from flask import jsonify, request


def fail(message: str, status: int = 400, **extra):
    """Uniform error body. `success: False` + `error` is what the web UI expects."""
    body = {"success": False, "error": message, "reply": message}
    body.update(extra)
    return jsonify(body), status


def body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def client_ip() -> str:
    # ProxyFix (see create_app) has already resolved X-Forwarded-For safely.
    return request.remote_addr or "unknown"


def user_agent() -> str:
    return (request.headers.get("User-Agent") or "")[:300]
