"""Live web search: Tavily when a key is set, DuckDuckGo otherwise."""
from __future__ import annotations

import logging

import requests

from ..config import Settings

log = logging.getLogger("omega.search")


def web_search(s: Settings, query: str, max_results: int = 5) -> list[dict]:
    query = (query or "").strip()[:300]
    if not query:
        return []
    if s.tavily_api_key:
        try:
            r = requests.post("https://api.tavily.com/search", timeout=20,
                              json={"api_key": s.tavily_api_key, "query": query, "max_results": max_results,
                                    "search_depth": "basic", "include_answer": False})
            r.raise_for_status()
            return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": (x.get("content") or "")[:600]}
                    for x in r.json().get("results", [])]
        except Exception:  # noqa: BLE001
            log.exception("Tavily failed — trying DuckDuckGo")
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        with DDGS() as d:
            return [{"title": x.get("title", ""), "url": x.get("href", ""), "snippet": (x.get("body") or "")[:600]}
                    for x in d.text(query, max_results=max_results)]
    except Exception:  # noqa: BLE001
        log.exception("DuckDuckGo search failed")
        return []


def format_results(results: list[dict]) -> str:
    if not results:
        return "No results found."
    return "\n".join(f"[{i}] {r['title']}\n    {r['url']}\n    {r['snippet']}" for i, r in enumerate(results, 1))
