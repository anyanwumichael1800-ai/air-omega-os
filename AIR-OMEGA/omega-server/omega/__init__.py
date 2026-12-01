"""AIR OMEGA Server — multi-user AI assistant backend (Flask + Supabase)."""
from __future__ import annotations

import logging
import os

from flask import Flask, jsonify, render_template, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

__version__ = "8.0.0"
log = logging.getLogger("omega")


def create_app(settings=None, *, connect_db: bool = True) -> Flask:
    from . import db
    from .config import load_settings, validate
    from .plans import build_plans

    s = settings or load_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    problems = validate(s)
    if problems and s.env != "test":
        raise RuntimeError("Configuration errors:\n  - " + "\n  - ".join(problems))

    here = os.path.dirname(os.path.abspath(__file__))
    app = Flask(__name__, template_folder=os.path.join(here, "templates"),
                static_folder=os.path.join(here, "static"), static_url_path="/static")
    app.config["OMEGA"] = s
    app.config["PLANS"] = build_plans(s)
    app.config["MAX_CONTENT_LENGTH"] = s.max_upload_mb * 1024 * 1024
    app.config["JSON_SORT_KEYS"] = False
    # One trusted proxy hop (Fly.io / Render / Railway / nginx) so client IPs are real.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    if s.allowed_origins:
        from flask_cors import CORS
        CORS(app, origins=list(s.allowed_origins), supports_credentials=False,
             allow_headers=["Content-Type", "Authorization"])

    if connect_db:
        db.init_pool(s.database_url, s.db_pool_max)

    from .ai.providers import LLMRouter
    from .memory.embeddings import Embedder
    from .services import Services
    app.extensions["omega"] = Services(settings=s, plans=app.config["PLANS"], llm=LLMRouter(s), embedder=Embedder(s))

    from . import auth, billing
    app.register_blueprint(auth.bp)
    app.register_blueprint(billing.bp)

    from .routes import register_routes
    register_routes(app)

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
        if s.is_prod:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if resp.mimetype == "application/json":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/healthz")
    def healthz():
        ok = db.ping()
        return jsonify({"status": "ok" if ok else "degraded", "db": ok, "version": __version__}), (200 if ok else 503)

    @app.errorhandler(404)
    def _404(_e):
        return jsonify({"success": False, "error": "Not found"}), 404

    @app.errorhandler(405)
    def _405(_e):
        return jsonify({"success": False, "error": "Method not allowed"}), 405

    @app.errorhandler(413)
    def _413(_e):
        return jsonify({"success": False, "error": f"File too large (max {s.max_upload_mb} MB)"}), 413

    @app.errorhandler(Exception)
    def _500(e):
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return jsonify({"success": False, "error": e.description}), e.code
        log.exception("Unhandled error")
        return jsonify({"success": False, "error": "Something went wrong on our side."}), 500

    return app
