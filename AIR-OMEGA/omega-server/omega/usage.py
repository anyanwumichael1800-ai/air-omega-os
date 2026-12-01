"""Per-user metering. Rolling 24h window, atomic across workers (advisory lock)."""
from __future__ import annotations

from dataclasses import dataclass

from . import db
from .plans import Plan, effective_tier


@dataclass
class UsageResult:
    ok: bool
    kind: str
    used: int
    limit: int
    resets_in_seconds: int = 0
    event_id: int | None = None

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)


def plan_for(user: dict, plans: dict[str, Plan]) -> Plan:
    return plans.get(effective_tier(user), plans["free"])


def consume(user: dict, plans: dict[str, Plan], kind: str) -> UsageResult:
    plan = plan_for(user, plans)
    limit = int(plan.limits.get(kind, 0))
    with db.transaction() as conn:
        conn.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{user['id']}:{kind}",))
        row = conn.execute(
            """select count(*) as n,
                      coalesce(extract(epoch from (min(created_at) + interval '24 hours' - now())), 0)::int as reset
               from usage_events
               where user_id=%s and kind=%s and created_at > now() - interval '24 hours'""",
            (user["id"], kind),
        ).fetchone()
        used = row["n"]
        if used >= limit:
            return UsageResult(False, kind, used, limit, max(0, row["reset"]))
        ev = conn.execute(
            "insert into usage_events(user_id, kind) values (%s, %s) returning id", (user["id"], kind)
        ).fetchone()
        return UsageResult(True, kind, used + 1, limit, max(0, row["reset"]), ev["id"])


def refund(event_id: int | None) -> None:
    """Give the unit back when the AI provider failed — customers should not pay for errors."""
    if event_id:
        db.execute("delete from usage_events where id=%s", (event_id,))


def snapshot(user: dict, plans: dict[str, Plan]) -> dict:
    plan = plan_for(user, plans)
    rows = db.query(
        """select kind, count(*) as n,
                  coalesce(extract(epoch from (min(created_at) + interval '24 hours' - now())), 0)::int as reset
           from usage_events where user_id=%s and created_at > now() - interval '24 hours' group by kind""",
        (user["id"],),
    )
    used = {r["kind"]: r for r in rows}
    out = {}
    for kind, limit in plan.limits.items():
        u = used.get(kind)
        out[kind] = {"used": u["n"] if u else 0, "limit": limit,
                     "remaining": max(0, limit - (u["n"] if u else 0)),
                     "resets_in_seconds": max(0, u["reset"]) if u else 0}
    return out
