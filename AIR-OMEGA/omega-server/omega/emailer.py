"""Transactional e-mail through Resend (https://resend.com). Never raises into a request."""
from __future__ import annotations

import html
import logging

import requests

from .config import Settings

log = logging.getLogger("omega.email")
RESEND_URL = "https://api.resend.com/emails"


def send_email(s: Settings, to: str, subject: str, html_body: str, text_body: str,
               idempotency_key: str | None = None) -> bool:
    if not s.resend_api_key:
        log.error("Cannot send e-mail: RESEND_API_KEY is not configured")
        return False
    headers = {"Authorization": f"Bearer {s.resend_api_key}", "Content-Type": "application/json"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        r = requests.post(
            RESEND_URL, headers=headers, timeout=15,
            json={"from": s.resend_from, "to": [to], "subject": subject, "html": html_body, "text": text_body},
        )
        if r.status_code >= 300:
            log.error("Resend rejected e-mail (%s): %s", r.status_code, r.text[:300])
            return False
        return True
    except requests.RequestException:
        log.exception("Resend request failed")
        return False


def _shell(s: Settings, title: str, intro: str, code: str, button_label: str | None, link: str | None,
           footer: str) -> str:
    app = html.escape(s.app_name)
    btn = (f'<p style="margin:24px 0"><a href="{html.escape(link)}" style="background:#00b8d4;color:#001018;'
           f'padding:12px 22px;border-radius:6px;text-decoration:none;font-weight:700">{html.escape(button_label)}</a></p>'
           if link and button_label else "")
    return f"""<!doctype html><html><body style="margin:0;background:#0b0f14;font-family:Arial,Helvetica,sans-serif">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 12px">
<table width="480" cellpadding="0" cellspacing="0" style="background:#111923;border:1px solid #1f2d3d;border-radius:10px;color:#dce6f0">
<tr><td style="padding:28px 32px">
<div style="letter-spacing:3px;font-size:12px;color:#00e5ff;font-weight:700">{app}</div>
<h1 style="font-size:20px;margin:14px 0 8px;color:#fff">{html.escape(title)}</h1>
<p style="font-size:14px;line-height:1.55;margin:0 0 18px;color:#b8c7d6">{html.escape(intro)}</p>
<div style="font-size:34px;letter-spacing:10px;font-weight:700;color:#fff;background:#0b0f14;border-radius:8px;
 padding:14px 0;text-align:center;font-family:'Courier New',monospace">{html.escape(code)}</div>
{btn}
<p style="font-size:12px;color:#7d8da0;line-height:1.5;margin:18px 0 0">{html.escape(footer)}</p>
</td></tr></table></td></tr></table></body></html>"""


def send_verification(s: Settings, to: str, code: str, link: str, minutes: int) -> bool:
    subject = f"{code} is your {s.app_name} verification code"
    intro = "Enter this code to verify your email address and activate your account."
    footer = f"This code expires in {minutes} minutes. If you did not create an account, ignore this email."
    text = f"{intro}\n\nCode: {code}\nOr open: {link}\n\n{footer}"
    return send_email(s, to, subject, _shell(s, "Verify your email", intro, code, "Verify my email", link, footer), text)


def send_password_reset(s: Settings, to: str, code: str, minutes: int) -> bool:
    subject = f"{code} is your {s.app_name} password reset code"
    intro = "Use this code to choose a new password."
    footer = f"This code expires in {minutes} minutes. If you did not ask for this, you can ignore it — your password is unchanged."
    text = f"{intro}\n\nCode: {code}\n\n{footer}"
    return send_email(s, to, subject, _shell(s, "Reset your password", intro, code, None, None, footer), text)


def send_receipt(s: Settings, to: str, plan_name: str, amount_display: str, expires: str, reference: str) -> bool:
    subject = f"{s.app_name} — payment received"
    text = f"Thank you! {plan_name} plan activated ({amount_display}).\nValid until {expires}.\nReference: {reference}"
    body = _shell(s, "Payment received", f"{plan_name} plan activated for {amount_display}. Valid until {expires}.",
                  "✓", None, None, f"Reference: {reference}")
    return send_email(s, to, subject, body, text, idempotency_key=f"receipt-{reference}")
