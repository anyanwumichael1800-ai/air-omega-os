"""HTML pages. The UI is a single static file; we only inject a tiny config block (no Jinja,
so stray `{{` in the JavaScript can never break rendering)."""
from __future__ import annotations

import json
import os

from flask import Blueprint, Response, current_app

bp = Blueprint("pages", __name__)
_CACHE: dict[str, str] = {}

CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data: blob: https://*.supabase.co; "
       "media-src 'self' blob: data:; connect-src 'self'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'none'")


def _html(name: str) -> str:
    if name not in _CACHE or current_app.debug:
        path = os.path.join(current_app.template_folder, name)
        with open(path, encoding="utf-8") as f:
            _CACHE[name] = f.read()
    cfg = {"appName": current_app.config["OMEGA"].app_name}
    return _CACHE[name].replace("<!--OMEGA_CONFIG-->", "<script>window.OMEGA_CONFIG=%s;</script>" % json.dumps(cfg))


def _page(name: str) -> Response:
    resp = Response(_html(name), mimetype="text/html")
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.get("/")
def index():
    return _page("index.html")


@bp.get("/landing")
def landing():
    return _page("landing.html")
