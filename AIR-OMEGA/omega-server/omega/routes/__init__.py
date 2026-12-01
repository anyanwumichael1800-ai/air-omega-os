"""Blueprint registry for everything outside auth/billing."""
from __future__ import annotations

from flask import Flask


def register_routes(app: Flask) -> None:
    from . import chat, media, memory, pages
    for m in (pages, chat, memory, media):
        app.register_blueprint(m.bp)
