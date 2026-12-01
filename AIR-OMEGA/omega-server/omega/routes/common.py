from __future__ import annotations

from flask import current_app, g, jsonify

from .. import usage
from ..http import fail


def svc():
    return current_app.extensions["omega"]


def consume_or_402(kind: str):
    """Returns (UsageResult, None) or (None, error_response) when the daily allowance is spent."""
    res = usage.consume(g.user, svc().plans, kind)
    if res.ok:
        return res, None
    paid = g.user["tier"] != "free"
    msg = (f"You've reached today's fair-use limit for this feature ({res.limit}/24h)." if paid else
           f"You've used all {res.limit} free {kind} requests for today. Upgrade for much higher limits.")
    return None, (jsonify({"success": False, "paywall": True, "error": msg, "reply": msg,
                           "resets_in_seconds": res.resets_in_seconds, "limit": res.limit}), 402)
