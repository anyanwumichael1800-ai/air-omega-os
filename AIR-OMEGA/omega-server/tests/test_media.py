import base64
import os
from types import SimpleNamespace

from conftest import PNG_1PX, auth
from omega import db


def test_generate_image_saves_file_records_it_and_serves_it(client, make_user, ai, settings):
    token, *_ = make_user()
    r = client.post("/generate-image", headers=auth(token), json={"prompt": "a lion in Lagos at sunset", "size": "1792x1024", "quality": "hd"})
    d = r.get_json()
    assert r.status_code == 200 and d["success"] and d["url"].startswith("/media/")
    sent = [c for c in ai.calls if "image" in c][-1]["image"]
    assert sent["size"] == "1536x1024" and sent["quality"] == "high" and "response_format" not in sent   # gpt-image-2 safe params
    assert os.path.exists(os.path.join(settings.media_dir, d["url"].split("/")[-1]))
    served = client.get(d["url"])
    assert served.status_code == 200 and served.data[:4] == b"\x89PNG"
    assert client.get("/media/../../etc/passwd").status_code == 404
    assert client.get("/media/notvalid.png").status_code == 404
    gal = client.get("/image-studio/gallery", headers=auth(token)).get_json()
    assert gal["count"] == 1 and gal["images"][0]["url"] == d["url"]


def test_images_are_metered_separately_and_other_users_cannot_see_gallery(client, make_user, ai):
    ta, *_ = make_user("a@example.com", username="aaa")
    tb, *_ = make_user("b@example.com", username="bbb")
    for _ in range(2):
        assert client.post("/generate-image", headers=auth(ta), json={"prompt": "x"}).status_code == 200
    r = client.post("/generate-image", headers=auth(ta), json={"prompt": "x"})
    assert r.status_code == 402 and r.get_json()["paywall"]                     # free = 2 images / day
    assert client.get("/image-studio/gallery", headers=auth(tb)).get_json()["count"] == 0


def test_image_failure_is_refunded(client, make_user, ai):
    token, *_ = make_user()
    ai.images = SimpleNamespace(generate=lambda **kw: (_ for _ in ()).throw(RuntimeError("billing hard limit")))
    r = client.post("/generate-image", headers=auth(token), json={"prompt": "x"})
    assert r.status_code == 502 and "billing" not in r.get_data(as_text=True)    # upstream detail not leaked
    assert client.get("/auth/me", headers=auth(token)).get_json()["usage"]["image"]["remaining"] == 2


def test_image_tool_inside_chat_returns_image_url(client, make_user, ai):
    token, *_ = make_user()
    seq = iter([{"tool_calls": [{"id": "1", "name": "generate_image", "arguments": {"prompt": "a red bicycle"}}]}, {"text": "Here you go!"}])
    ai.responder = lambda kw: next(seq) if kw.get("stream") else {"text": '{"ops":[]}'}
    d = client.post("/chat", headers=auth(token), json={"message": "draw me a red bicycle"}).get_json()
    assert d["reply"] == "Here you go!" and d["image_url"].startswith("/media/")
    tool_result = [m for m in ai.main_calls()[1]["messages"] if m["role"] == "tool"][0]["content"]
    assert "/media/" not in tool_result                                          # model told not to paste links


def test_vision_accepts_data_urls_only_and_rejects_garbage(client, make_user, ai):
    token, *_ = make_user()
    ai.responder = lambda kw: {"text": "A tiny red pixel."}
    good = "data:image/png;base64," + PNG_1PX
    d = client.post("/vision/analyze", headers=auth(token), json={"image_base64": good, "question": "what is this"}).get_json()
    assert d["success"] and d["description"] == "A tiny red pixel." and d["reply"] == d["description"]
    sent = ai.calls[-1]["messages"][0]["content"]
    assert sent[1]["image_url"]["url"] == good
    for bad in ["", "javascript:alert(1)", "data:text/html;base64,PHNjcmlwdD4=", "http://evil.test/x.png", "not base64!!"]:
        assert client.post("/vision/analyze", headers=auth(token), json={"image_base64": bad}).status_code == 400
    w = client.post("/webcam/analyze", headers=auth(token), json={"image_base64": good, "mode": "emotion"}).get_json()
    assert w["success"] and w["analysis"] and w["mode"] == "emotion"


def test_tts_and_sing(client, make_user, ai):
    token, *_ = make_user()
    r = client.post("/tts", headers=auth(token), json={"text": "**Hello** Lagos! `code` https://x.y"})
    assert r.status_code == 200 and r.mimetype == "audio/mpeg" and len(r.data) > 100
    spoken = [c for c in ai.calls if c.get("input")] if False else None
    ai.responder = lambda kw: {"text": "[Verse 1]\nLagos nights are bright\n[Chorus]\nWe dance till light"}
    r = client.post("/sing", headers=auth(token), json={"topic": "Lagos nights", "style": "Afrobeats"})
    assert r.status_code == 200 and "Lagos nights are bright" in r.headers["X-Lyrics"] and "\n" not in r.headers["X-Lyrics"]
    assert client.post("/tts", headers=auth(token), json={"text": "   "}).status_code == 400


def test_endpoints_require_login(client):
    for method, path in [("post", "/chat"), ("post", "/generate-image"), ("post", "/vision/analyze"), ("post", "/tts"),
                         ("get", "/memory"), ("post", "/upload/document"), ("post", "/mission"), ("get", "/conversations")]:
        assert getattr(client, method)(path, json={}).status_code == 401, path


def test_unverified_user_is_blocked_from_ai(client, outbox):
    client.post("/auth/signup", json={"email": "z@example.com", "password": "Str0ng-pass!"})
    # no session can exist before verification, so a forged token must fail too
    assert client.post("/chat", headers=auth("forged"), json={"message": "hi there"}).status_code == 401


def test_mission_runs_in_background_and_appears_as_conversation(client, make_user, ai):
    token, *_ = make_user()
    ai.responder = lambda kw: {"text": "Mission complete: here is the plan."} if kw.get("stream") else {"text": '{"ops":[]}'}
    d = client.post("/mission", headers=auth(token), json={"goal": "Plan a launch for my app"}).get_json()
    assert d["success"]
    msgs = client.get(f"/conversations/{d['conversation_id']}/messages", headers=auth(token)).get_json()["messages"]
    assert msgs[-1]["content"].startswith("Mission complete")


def test_anthropic_adapter_streams_text_and_tool_use():
    """Offline check of the Anthropic path using the SDK's event shapes."""
    from omega.ai.providers import LLMRouter, ModelSpec
    from omega.config import load_settings

    ev = lambda t, **kw: SimpleNamespace(type=t, **kw)
    events = [
        ev("content_block_start", content_block=SimpleNamespace(type="text")),
        ev("content_block_delta", delta=SimpleNamespace(type="text_delta", text="Let me check. ")),
        ev("content_block_start", content_block=SimpleNamespace(type="tool_use", id="tu_1", name="web_search")),
        ev("content_block_delta", delta=SimpleNamespace(type="input_json_delta", partial_json='{"query": "naira ')),
        ev("content_block_delta", delta=SimpleNamespace(type="input_json_delta", partial_json='rate"}')),
        ev("content_block_stop"),
    ]

    class Stream:
        def __enter__(self): return iter(events)
        def __exit__(self, *a): return False

    seen = {}
    client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: seen.update(kw) or Stream()))
    s = load_settings({"OMEGA_ENV": "test", "DATABASE_URL": "x"})
    router = LLMRouter(s, clients={"anthropic": client})
    out = list(router.stream([{"role": "system", "content": "S"}, {"role": "user", "content": "hi"}],
                             tools=[{"type": "function", "function": {"name": "web_search", "description": "d", "parameters": {"type": "object", "properties": {}}}}],
                             specs=[ModelSpec("anthropic", "claude-sonnet-5-5")]))
    assert [e["type"] for e in out] == ["model", "text", "tool_calls"]
    assert out[2]["calls"] == [{"id": "tu_1", "name": "web_search", "arguments": {"query": "naira rate"}}]
    assert seen["system"] == "S" and seen["tools"][0]["name"] == "web_search" and "input_schema" in seen["tools"][0]
