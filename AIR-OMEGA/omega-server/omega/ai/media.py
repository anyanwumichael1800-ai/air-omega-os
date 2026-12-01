"""Image generation, text-to-speech and vision."""
from __future__ import annotations

import base64
import re

import requests

from .. import storage
from .providers import AllModelsFailed, ModelSpec, parse_spec

SIZE_MAP = {"1024x1024": "1024x1024", "1792x1024": "1536x1024", "1024x1792": "1024x1536",
            "1536x1024": "1536x1024", "1024x1536": "1024x1536", "auto": "auto"}
QUALITY_MAP = {"standard": "medium", "hd": "high", "low": "low", "medium": "medium", "high": "high", "auto": "auto"}


def _openai(svc):
    if "openai" in svc.llm._clients:
        return svc.llm._clients["openai"]
    return svc.llm._client("openai")


def generate_image(svc, user_id, prompt: str, size: str = "1024x1024", quality: str = "medium") -> dict:
    s = svc.settings
    if not prompt.strip():
        raise ValueError("A prompt is required.")
    resp = _openai(svc).images.generate(model=s.image_model, prompt=prompt[:4000], n=1,
                                        size=SIZE_MAP.get(size, "1024x1024"), quality=QUALITY_MAP.get(quality, "medium"))
    item = resp.data[0]
    if getattr(item, "b64_json", None):
        data = base64.b64decode(item.b64_json)
    elif getattr(item, "url", None):
        data = requests.get(item.url, timeout=30).content
    else:
        raise RuntimeError("Image API returned no image")
    url = storage.save_bytes(s, user_id, "image", data, "png", prompt)
    return {"url": url, "revised_prompt": getattr(item, "revised_prompt", None) or prompt}


_MD = [(re.compile(r"```.*?```", re.S), " "), (re.compile(r"`[^`]*`"), " "), (re.compile(r"https?://\S+"), " "),
       (re.compile(r"[*_#>~|]+"), " "), (re.compile(r"!?\[([^\]]*)\]\([^)]*\)"), r"\1")]


def clean_for_speech(text: str) -> str:
    for rx, rep in _MD:
        text = rx.sub(rep, text)
    return re.sub(r"[ \t]+", " ", text).strip()


def tts_bytes(svc, text: str, voice: str | None = None, speed: float = 1.0) -> bytes:
    s = svc.settings
    text = clean_for_speech(text)[:12000]
    if not text:
        raise ValueError("Nothing to speak.")
    chunks, cur = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if len(cur) + len(sent) + 1 <= 3800:
            cur = f"{cur} {sent}".strip()
        else:
            if cur:
                chunks.append(cur)
            cur = sent[:3800]
    if cur:
        chunks.append(cur)
    out = bytearray()
    client = _openai(svc)
    for c in chunks:
        r = client.audio.speech.create(model=s.tts_model, voice=voice or s.tts_voice, input=c,
                                       speed=min(4.0, max(0.25, speed)), response_format="mp3")
        out += r.content
    return bytes(out)


def vision_describe(svc, image_data_url: str, question: str, max_tokens: int = 1000) -> str:
    spec: ModelSpec = parse_spec(svc.settings.vision_model)
    messages = [{"role": "user", "content": [
        {"type": "text", "text": question[:2000]},
        {"type": "image_url", "image_url": {"url": image_data_url, "detail": "high"}}]}]
    text = svc.llm.complete(messages, spec=spec, max_tokens=max_tokens, temperature=0.3)
    if not text:
        raise AllModelsFailed("Vision model returned nothing")
    return text.strip()


def normalize_image_input(raw: str) -> str | None:
    """Accept a data URL or bare base64; return a safe data URL (jpeg/png/webp/gif only)."""
    if not raw:
        return None
    if raw.startswith("data:"):
        m = re.match(r"^data:(image/(?:png|jpeg|jpg|webp|gif));base64,([A-Za-z0-9+/=\s]+)$", raw)
        return f"data:{m.group(1)};base64,{m.group(2).strip()}" if m else None
    if re.fullmatch(r"[A-Za-z0-9+/=\s]+", raw):
        return f"data:image/jpeg;base64,{raw.strip()}"
    return None
