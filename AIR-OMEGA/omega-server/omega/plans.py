"""Pricing and limits. Edit PLAN_DEFAULTS here, or override prices with PLAN_PRICES_JSON."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone

from .config import Settings, parse_plan_overrides

CURRENCY_SYMBOL = {"NGN": "₦", "USD": "$", "GHS": "GH₵", "ZAR": "R", "KES": "KSh"}

# Fair-use limits per rolling 24 hours. Paid plans say "unlimited" in marketing
# copy but are capped so one customer cannot run up your AI bill.
FREE_LIMITS = {"chat": 15, "image": 2, "tts": 10, "vision": 5, "upload": 3}
PAID_LIMITS = {"chat": 400, "image": 40, "tts": 300, "vision": 100, "upload": 50}


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    duration_days: int          # 0 = free forever
    price_minor: int            # kobo / cents
    currency: str
    limits: dict
    tagline: str = ""

    @property
    def paid(self) -> bool:
        return self.price_minor > 0

    def display_price(self) -> str:
        sym = CURRENCY_SYMBOL.get(self.currency, self.currency + " ")
        major = self.price_minor / 100
        return f"{sym}{major:,.0f}" if major == int(major) else f"{sym}{major:,.2f}"


# Default prices are in NGN minor units (kobo). 500000 kobo = ₦5,000.
_DEFAULT_PRICES = {"weekly": 500_000, "monthly": 1_500_000, "yearly": 12_000_000}
_DURATIONS = {"weekly": 7, "monthly": 30, "yearly": 365}
_NAMES = {"free": "Free", "weekly": "Weekly", "monthly": "Monthly", "yearly": "Yearly"}


def build_plans(s: Settings) -> dict[str, Plan]:
    overrides = parse_plan_overrides(s.plan_prices_json)
    plans = {"free": Plan("free", "Free", 0, 0, s.paystack_currency, dict(FREE_LIMITS), "15 questions every 24 hours")}
    for key, default in _DEFAULT_PRICES.items():
        ov = overrides.get(key, default)
        price = ov.get("price_minor", default) if isinstance(ov, dict) else ov
        try:
            price = int(price)
        except (TypeError, ValueError):
            price = default
        plans[key] = Plan(key, _NAMES[key], _DURATIONS[key], max(price, 0), s.paystack_currency,
                          dict(PAID_LIMITS), "Unlimited-feel chat, images, voice and memory")
    return plans


def effective_tier(user: dict, now: datetime | None = None) -> str:
    """A paid tier that has expired behaves as 'free' (and is reported as such)."""
    now = now or datetime.now(timezone.utc)
    exp = user.get("tier_expires_at")
    if user.get("tier") and user["tier"] != "free" and exp and exp > now:
        return user["tier"]
    return "free"
