"""Test harness: real Postgres + pgvector, fake Resend / Paystack / AI providers."""
from __future__ import annotations

import base64
import json as _json
import os
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

TEST_DB = os.getenv("TEST_DATABASE_URL", "postgresql://postgres@/airtest?host=/tmp&port=5433")


class Outbox:
    """Captures every e-mail the app tries to send through Resend."""
    def __init__(self):
        self.sent: list[dict] = []

    def last_code(self, to: str | None = None) -> str:
        msgs = [m for m in self.sent if to is None or to in m["to"]]
        return re.search(r"Code: (\d{6})", msgs[-1]["text"]).group(1)

    def last_link(self) -> str:
        return re.search(r"open: (\S+)", self.sent[-1]["text"]).group(1)


class FakePaystack:
    def __init__(self):
        self.initialized: list[dict] = []
        self.verify_result: dict | None = None
        self.fail_init = False

    def initialize(self, **kw):
        from omega.billing import PaystackError
        if self.fail_init:
            raise PaystackError("boom")
        self.initialized.append(kw)
        return {"authorization_url": f"https://checkout.paystack.com/{kw['reference']}",
                "access_code": "ac", "reference": kw["reference"]}

    def verify(self, reference):
        from omega.billing import PaystackError
        if self.verify_result is None:
            raise PaystackError("no result")
        return self.verify_result


@pytest.fixture(scope="session")
def settings():
    import migrate
    from omega.config import load_settings
    migrate.apply_migrations(TEST_DB, verbose=False)
    return load_settings({
        "OMEGA_ENV": "test", "SECRET_KEY": "t" * 40, "DATABASE_URL": TEST_DB,
        "BASE_URL": "http://localhost:5000", "RESEND_API_KEY": "re_test",
        "RESEND_FROM": "Test <noreply@example.com>", "PAYSTACK_SECRET_KEY": "sk_test_secret",
        "PAYSTACK_CURRENCY": "NGN", "EMBEDDING_PROVIDER": "fake", "OMEGA_SYNC_BACKGROUND": "1",
        "OPENAI_API_KEY": "sk-test", "MEDIA_DIR": tempfile.mkdtemp(prefix="omega-media-"),
        "OMEGA_UTILITY_MODEL": "openai:gpt-4.1-mini",
    })


@pytest.fixture()
def outbox(monkeypatch):
    box = Outbox()

    class R:
        status_code = 200
        text = "{}"

    def fake_post(url, headers=None, json=None, timeout=None):
        assert url == "https://api.resend.com/emails"
        assert headers["Authorization"] == "Bearer re_test"
        box.sent.append(json)
        return R()

    monkeypatch.setattr("omega.emailer.requests.post", fake_post)
    return box


@pytest.fixture()
def paystack():
    return FakePaystack()


@pytest.fixture()
def app(settings, outbox, paystack):
    from omega import create_app, db
    application = create_app(settings)
    application.config["PAYSTACK_CLIENT"] = paystack
    application.config["TESTING"] = True
    with db.pool().connection() as c:
        c.execute("truncate users, rate_events, webhook_events cascade")
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def make_user(client, outbox):
    """Create + verify a user, return (token, email, user_id)."""
    counter = {"n": 0}

    def _make(email=None, password="Str0ng-pass!", username=None):
        counter["n"] += 1
        email = email or f"user{counter['n']}@example.com"
        r = client.post("/auth/signup", json={"email": email, "password": password, "username": username or f"user{counter['n']}"})
        assert r.status_code == 200, r.get_json()
        code = outbox.last_code(email)
        r = client.post("/auth/verify-email", json={"email": email, "code": code})
        assert r.status_code == 200, r.get_json()
        d = r.get_json()
        return d["token"], email, d["user_id"]

    return _make


def auth(token):
    return {"Authorization": f"Bearer {token}"}


# ── Fake OpenAI-compatible client ───────────────────────────────────────────
PNG_1PX = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")).decode()


class FakeOpenAI:
    """Scriptable stand-in for openai.OpenAI. `responder(kwargs) -> {"text":..., "tool_calls":[...]}`."""

    def __init__(self):
        self.calls: list[dict] = []
        self.responder = lambda kw: {"text": "Hello from fake AI."}
        self.fail_models: set[str] = set()
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.images = SimpleNamespace(generate=self._image)
        self.audio = SimpleNamespace(speech=SimpleNamespace(create=lambda **kw: SimpleNamespace(content=b"ID3fake-mp3" * 20)))

    def main_calls(self):  # the user-facing chat calls (not memory extraction / summaries)
        return [c for c in self.calls if c.get("stream")]

    def _create(self, **kw):
        self.calls.append(kw)
        if kw["model"] in self.fail_models:
            raise RuntimeError(f"{kw['model']} is down")
        out = self.responder(kw)
        if not kw.get("stream"):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=out.get("text", "")))])
        return self._chunks(out)

    @staticmethod
    def _chunks(out):
        text = out.get("text", "")
        for i in range(0, len(text), 4):
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text[i:i + 4], tool_calls=None))])
        for idx, tc in enumerate(out.get("tool_calls", [])):
            args = _json.dumps(tc["arguments"])
            half = len(args) // 2
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None, tool_calls=[SimpleNamespace(
                index=idx, id=tc["id"], function=SimpleNamespace(name=tc["name"], arguments=args[:half]))]))])
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None, tool_calls=[SimpleNamespace(
                index=idx, id=None, function=SimpleNamespace(name=None, arguments=args[half:]))]))])

    def _image(self, **kw):
        self.calls.append({"image": kw})
        return SimpleNamespace(data=[SimpleNamespace(b64_json=PNG_1PX, revised_prompt="revised: " + kw["prompt"])])


@pytest.fixture()
def ai(app):
    fake = FakeOpenAI()
    app.extensions["omega"].llm._clients["openai"] = fake
    return fake


@pytest.fixture()
def svc(app):
    return app.extensions["omega"]


def is_extractor(kw) -> bool:
    return kw["messages"][0]["content"].startswith("You maintain the long-term memory")


def is_summary(kw) -> bool:
    return kw["messages"][0]["content"].startswith("You compress chat history")
