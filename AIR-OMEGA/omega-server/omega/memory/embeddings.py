"""Text → vector. Providers: openai (real), fake (offline dev/tests), none (keyword search only)."""
from __future__ import annotations

import hashlib
import logging
import math
import re

from ..config import Settings

log = logging.getLogger("omega.embeddings")
_TOKEN = re.compile(r"[A-Za-z0-9\u00C0-\uFFFF']+")
MAX_CHARS = 8000
DIM = 1536  # the database column is vector(1536); text-embedding-3-small is asked for exactly this


class Embedder:
    def __init__(self, s: Settings, client=None):
        self.s = s
        self.provider = s.embedding_provider
        self._client = client
        if self.provider == "openai" and not (s.openai_api_key or client):
            log.warning("EMBEDDING_PROVIDER=openai but OPENAI_API_KEY is missing — falling back to keyword memory search.")
            self.provider = "none"

    @property
    def enabled(self) -> bool:
        return self.provider in ("openai", "fake")

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        """Returns one vector per text, or None if embeddings are unavailable (callers degrade to FTS)."""
        if not texts or not self.enabled:
            return None
        texts = [(t or " ")[:MAX_CHARS] for t in texts]
        try:
            if self.provider == "fake":
                return [fake_vector(t) for t in texts]
            return self._openai(texts)
        except Exception:  # noqa: BLE001
            log.exception("Embedding call failed — continuing without vectors")
            return None

    def embed_one(self, text: str) -> list[float] | None:
        out = self.embed([text])
        return out[0] if out else None

    def _openai(self, texts: list[str]) -> list[list[float]]:
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.s.openai_api_key, base_url=self.s.openai_base_url or None)
        kw = {"model": self.s.embedding_model, "input": texts}
        if self.s.embedding_model.startswith("text-embedding-3"):
            kw["dimensions"] = DIM
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            kw["input"] = texts[i:i + 64]
            resp = self._client.embeddings.create(**kw)
            out.extend(d.embedding for d in resp.data)
        return out


def fake_vector(text: str) -> list[float]:
    """Deterministic hashed bag-of-words. Not semantic, but texts that share words score
    higher — enough to exercise the whole retrieval pipeline offline."""
    v = [0.0] * DIM
    for tok in _TOKEN.findall(text.lower()):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        v[h % DIM] += 1.0
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]
