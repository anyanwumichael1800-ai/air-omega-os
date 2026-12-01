"""Where generated images / audio live: Supabase Storage when configured, local disk otherwise."""
from __future__ import annotations

import logging
import os
import re
import uuid

import requests

from . import db

log = logging.getLogger("omega.storage")
SAFE_NAME = re.compile(r"^[a-f0-9]{32}\.(png|jpg|jpeg|webp|mp3)$")
MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "mp3": "audio/mpeg"}


def save_bytes(s, user_id, kind: str, data: bytes, ext: str = "png", prompt: str | None = None) -> str:
    name = f"{uuid.uuid4().hex}.{ext}"
    url = None
    if s.supabase_url and s.supabase_service_key:
        try:
            path = f"{user_id}/{name}"
            r = requests.post(f"{s.supabase_url}/storage/v1/object/{s.storage_bucket}/{path}", data=data, timeout=30,
                              headers={"Authorization": f"Bearer {s.supabase_service_key}", "apikey": s.supabase_service_key,
                                       "Content-Type": MIME.get(ext, "application/octet-stream")})
            if r.status_code < 300:
                url = f"{s.supabase_url}/storage/v1/object/public/{s.storage_bucket}/{path}"
            else:
                log.error("Supabase Storage upload failed (%s): %s", r.status_code, r.text[:200])
        except requests.RequestException:
            log.exception("Supabase Storage unreachable — saving locally")
    if url is None:
        os.makedirs(s.media_dir, exist_ok=True)
        with open(os.path.join(s.media_dir, name), "wb") as f:
            f.write(data)
        url = f"/media/{name}"
    db.execute("insert into media(user_id, kind, url, prompt) values (%s,%s,%s,%s)", (user_id, kind, url, (prompt or "")[:500]))
    return url


def list_media(user_id, kind: str = "image", limit: int = 50) -> list[dict]:
    return db.query("select url, prompt, created_at from media where user_id=%s and kind=%s order by created_at desc limit %s",
                    (user_id, kind, limit))
