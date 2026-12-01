"""Image studio, vision, webcam, voice, singing, weather and background missions."""
from __future__ import annotations

import logging
import re
import time

import requests
from flask import Blueprint, Response, current_app, g, jsonify, request, send_from_directory

from .. import storage, usage
from ..ai import media
from ..ai.providers import parse_spec
from ..auth import require_auth
from ..http import body, fail
from ..memory import store
from .common import consume_or_402, svc

log = logging.getLogger("omega.media")
bp = Blueprint("media", __name__)

WEBCAM_MODES = {
    "describe": "Describe everything you see in this webcam frame in detail: the room, who is there, what they are doing.",
    "read": "Read and transcribe ALL text visible in this image: signs, screens, documents, labels.",
    "emotion": "Look at the person in this frame. Describe their facial expression and body language and what mood they appear to show. Be specific, and note this is an impression, not a certainty.",
    "objects": "List every object you can see: furniture, electronics, clothing, food, anything visible. Be thorough.",
    "security": "Treat this as a camera frame. Describe: 1) how many people are present 2) what they are doing 3) anything unusual 4) location details.",
    "gesture": "Describe the hand gestures and body language of the person in this frame and what they may be communicating.",
    "scan": "Scan this image for QR codes, barcodes, product labels, prices and text on screens. Extract any readable information.",
    "scene": "Analyse the scene: lighting, room type, approximate time of day, mood and background details.",
}


# ── images ──────────────────────────────────────────────────────────────────
def _gen(prompt, size, quality):
    res, deny = consume_or_402("image")
    if deny:
        return deny
    try:
        img = media.generate_image(svc(), g.user["id"], prompt, size, quality)
    except ValueError as e:
        usage.refund(res.event_id)
        return fail(str(e))
    except Exception as e:  # noqa: BLE001
        usage.refund(res.event_id)
        log.warning("Image generation failed: %s", e)
        return fail("Image generation failed. Please try again.", 502)
    return jsonify({"success": True, "url": img["url"], "local_url": img["url"], "revised_prompt": img["revised_prompt"]})


@bp.post("/generate-image")
@bp.post("/image-studio/generate")
@bp.post("/api/generate-image")
@require_auth()
def generate_image():
    d = body()
    return _gen((d.get("prompt") or "").strip(), d.get("size", "1024x1024"), d.get("quality", "standard"))


@bp.post("/image-studio/variations")
@require_auth()
def variations():
    d = body()
    prompt = (d.get("prompt") or "").strip()
    if not prompt:
        return fail("A prompt is required.")
    count = max(1, min(int(d.get("count", 2) or 2), 4))
    styles = ["", ", cinematic lighting, dramatic mood", ", soft pastel palette, minimalist composition", ", highly detailed, vibrant colours"]
    images = []
    for i in range(count):
        res, deny = consume_or_402("image")
        if deny:
            break
        try:
            images.append({"url": media.generate_image(svc(), g.user["id"], prompt + styles[i], d.get("size", "1024x1024"), "medium")["url"]})
        except Exception:  # noqa: BLE001
            usage.refund(res.event_id)
    if not images:
        return fail("Could not generate variations right now.", 502)
    return jsonify({"success": True, "images": images})


@bp.get("/image-studio/gallery")
@require_auth()
def gallery():
    rows = storage.list_media(g.user["id"], "image", 60)
    return jsonify({"success": True, "count": len(rows),
                    "images": [{"url": r["url"], "filename": r["url"].rsplit("/", 1)[-1], "prompt": r["prompt"],
                                "created": int(r["created_at"].timestamp())} for r in rows]})


@bp.get("/media/<name>")
def serve_media(name):
    if not storage.SAFE_NAME.match(name):
        return fail("Not found", 404)
    return send_from_directory(svc().settings.media_dir, name, max_age=86400 * 30)


# ── vision ──────────────────────────────────────────────────────────────────
def _vision(question: str, raw_image: str):
    data_url = media.normalize_image_input(raw_image or "")
    if not data_url:
        return None, fail("No valid image provided (PNG, JPEG, WebP or GIF).")
    if len(data_url) > 14_000_000:
        return None, fail("Image too large.", 413)
    res, deny = consume_or_402("vision")
    if deny:
        return None, deny
    try:
        return media.vision_describe(svc(), data_url, question), None
    except Exception as e:  # noqa: BLE001
        usage.refund(res.event_id)
        log.warning("Vision failed: %s", e)
        return None, fail("Could not analyse the image right now.", 502)


@bp.post("/vision/analyze")
@bp.post("/image-studio/analyze")
@require_auth()
def analyze():
    d = body()
    text, err = _vision(d.get("question") or "Describe this image in full detail, including any text.", d.get("image_base64", ""))
    return err or jsonify({"success": True, "description": text, "reply": text})


@bp.post("/webcam/analyze")
@require_auth()
def webcam():
    d = body()
    mode = d.get("mode", "describe")
    question = (d.get("question") or "").strip() if mode == "custom" else WEBCAM_MODES.get(mode, WEBCAM_MODES["describe"])
    text, err = _vision(question or "Describe what you see.", d.get("image_base64", ""))
    return err or jsonify({"success": True, "analysis": text, "mode": mode})


# ── voice ───────────────────────────────────────────────────────────────────
@bp.post("/tts")
@require_auth()
def tts():
    d = body()
    text = (d.get("text") or "").strip()
    if not text:
        return fail("No text.")
    res, deny = consume_or_402("tts")
    if deny:
        return deny
    try:
        audio = media.tts_bytes(svc(), text, d.get("voice"), float(d.get("speed", 1.0)))
    except ValueError as e:
        usage.refund(res.event_id)
        return fail(str(e))
    except Exception:  # noqa: BLE001
        usage.refund(res.event_id)
        log.exception("TTS failed")
        return fail("Speech synthesis failed.", 502)
    return Response(audio, mimetype="audio/mpeg", headers={"Content-Length": str(len(audio)), "Cache-Control": "no-store"})


@bp.post("/sing")
@require_auth()
def sing():
    d = body()
    topic = (d.get("topic") or "").strip()[:300]
    style = (d.get("style") or "Afrobeats").strip()[:60]
    if not topic:
        return fail("No topic.")
    res, deny = consume_or_402("tts")
    if deny:
        return deny
    s = svc()
    try:
        lyrics = s.llm.complete(
            [{"role": "system", "content": "You are an award-winning songwriter."},
             {"role": "user", "content": f"Write an original {style} song about: {topic}. Use [Verse 1], [Chorus], [Verse 2], [Bridge] labels. "
                                         "Emotional, rhythmic, singable. Output ONLY the lyrics."}],
            max_tokens=700, temperature=0.9)
        spoken = re.sub(r"\[.*?\]|\(.*?\)", " ", lyrics)
        spoken = re.sub(r"\n+", ", ", spoken)
        audio = media.tts_bytes(s, spoken, speed=0.92)
    except Exception:  # noqa: BLE001
        usage.refund(res.event_id)
        log.exception("Sing failed")
        return fail("Could not compose the song right now.", 502)
    header = re.sub(r"[\r\n]+", " | ", lyrics)[:500].encode("ascii", "ignore").decode()
    return Response(audio, mimetype="audio/mpeg", headers={"X-Lyrics": header, "Cache-Control": "no-store"})


@bp.post("/voice/interrupt")
def voice_interrupt():
    return jsonify({"success": True})  # playback is client-side; endpoint kept for UI compatibility


# ── weather (Open-Meteo, no key) ────────────────────────────────────────────
_wx: dict = {}


@bp.get("/weather")
def weather():
    city = (request.args.get("city") or svc().settings.default_city)[:60]
    hit = _wx.get(city.lower())
    if hit and time.time() - hit[0] < 600:
        return jsonify({"weather": hit[1]})
    try:
        geo = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1}, timeout=8).json()["results"][0]
        cw = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8,
                          params={"latitude": geo["latitude"], "longitude": geo["longitude"], "current_weather": "true"}).json()["current_weather"]
        text = f"Weather in {geo['name']}: {cw['temperature']}°C, wind {cw['windspeed']} km/h"
    except Exception:  # noqa: BLE001
        text = f"Weather in {city}: unavailable"
    else:
        _wx[city.lower()] = (time.time(), text)
    return jsonify({"weather": text})


# ── missions: a goal the assistant works on in the background ───────────────
@bp.post("/mission")
@require_auth()
def mission():
    goal = (body().get("goal") or "").strip()[:1000]
    if not goal:
        return fail("Describe the mission.")
    _, deny = consume_or_402("chat")
    if deny:
        return deny
    s, user = svc(), g.user
    conv = store.create_conversation(user["id"], f"Mission: {goal[:50]}")
    prompt = (f"MISSION: {goal}\n\nWork on this autonomously: break it into steps, use your tools (web search, calculator) as needed, "
              "and deliver a complete, well-organised final result.")

    def job():
        from ..ai import brain
        brain.chat_once(s, user, conv, prompt)

    s.background(job)
    return jsonify({"success": True, "status": "queued", "conversation_id": str(conv["id"])})
