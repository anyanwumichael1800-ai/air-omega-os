"""Shared service container, built once in create_app and reachable as app.extensions['omega']."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import logging

from .ai.providers import LLMRouter
from .config import Settings
from .memory.embeddings import Embedder
from .plans import Plan

log = logging.getLogger("omega.services")


@dataclass
class Services:
    settings: Settings
    plans: dict[str, Plan]
    llm: LLMRouter
    embedder: Embedder
    pool: ThreadPoolExecutor = field(default_factory=lambda: ThreadPoolExecutor(max_workers=4, thread_name_prefix="omega-bg"))

    def background(self, fn, *args, **kw) -> None:
        """Run fn off the request path (inline when OMEGA_SYNC_BACKGROUND=1, used by tests)."""
        def run():
            try:
                fn(*args, **kw)
            except Exception:  # noqa: BLE001
                log.exception("Background job %s failed", getattr(fn, "__name__", fn))
        if self.settings.sync_background:
            run()
        else:
            self.pool.submit(run)
