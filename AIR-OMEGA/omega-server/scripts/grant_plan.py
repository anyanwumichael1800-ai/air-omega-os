#!/usr/bin/env python3
"""Operator tool: give a customer a plan (comped / manual bank-transfer sale) or make an admin.

    python scripts/grant_plan.py --email jane@example.com --plan monthly
    python scripts/grant_plan.py --email jane@example.com --plan monthly --days 90
    python scripts/grant_plan.py --email me@example.com --admin
    python scripts/grant_plan.py --email jane@example.com --suspend      # / --unsuspend
"""
from __future__ import annotations

import argparse
import os
import sys

import psycopg
from dotenv import load_dotenv

load_dotenv()
DAYS = {"weekly": 7, "monthly": 30, "yearly": 365}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--plan", choices=DAYS)
    ap.add_argument("--days", type=int)
    ap.add_argument("--admin", action="store_true")
    ap.add_argument("--suspend", action="store_true")
    ap.add_argument("--unsuspend", action="store_true")
    a = ap.parse_args()
    url = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
    if not url:
        sys.exit("DATABASE_URL is not set.")
    with psycopg.connect(url, prepare_threshold=None) as conn:
        if not conn.execute("select 1 from users where email=%s", (a.email.lower(),)).fetchone():
            sys.exit("No such user.")
        if a.plan:
            conn.execute(
                "update users set tier=%s, tier_expires_at = greatest(coalesce(tier_expires_at, now()), now()) + make_interval(days => %s) where email=%s",
                (a.plan, a.days or DAYS[a.plan], a.email.lower()))
            print(f"✓ {a.email}: {a.plan} for {a.days or DAYS[a.plan]} days")
        if a.admin:
            conn.execute("update users set is_admin=true where email=%s", (a.email.lower(),)); print("✓ admin granted")
        if a.suspend or a.unsuspend:
            conn.execute("update users set status=%s where email=%s", ("suspended" if a.suspend else "active", a.email.lower()))
            if a.suspend:
                conn.execute("update sessions set revoked_at=now() where user_id=(select id from users where email=%s) and revoked_at is null", (a.email.lower(),))
            print("✓ suspended" if a.suspend else "✓ reactivated")


if __name__ == "__main__":
    main()
