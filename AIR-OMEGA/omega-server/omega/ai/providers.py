"""Model router: one streaming interface over OpenAI-compatible APIs (OpenAI, Groq, OpenRouter,
Together…) and Anthropic, with automatic fallback down a configurable chain.

Events yielded by `LLMRouter.stream`:
    {"type": "model", "model": "openai:gpt-4o"}
    {"type": "text", "text": "..."}
    {"type": "tool_calls", "calls": [{"id", "name", "arguments"(dict)}]}
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Iterator

from ..config import Settings

log = logging.getLogger("omega.llm")

OPENAI_COMPAT_BASE = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str

    def __str__(self) -> str:
        return f"{self.provider}:{self.model}"


def parse_spec(text: str) -> ModelSpec:
    provider, _, model = text.partition(":")
    return ModelSpec(provider.strip().lower(), model.strip())


class AllModelsFailed(RuntimeError):
    pass


class LLMRouter:
    def __init__(self, s: Settings, clients: dict[str, Any] | None = None):
        self.s = s
        self._clients: dict[str, Any] = dict(clients or {})

    # ── configuration ───────────────────────────────────────────────────────
    def chain(self) -> list[ModelSpec]:
        if self.s.model_chain:
            return [parse_spec(x) for x in self.s.model_chain]
        out: list[ModelSpec] = []
        if self.s.openai_api_key or "openai" in self._clients:
            out += [ModelSpec("openai", "gpt-4o"), ModelSpec("openai", "gpt-4.1-mini")]
        if self.s.anthropic_api_key or "anthropic" in self._clients:
            out.append(ModelSpec("anthropic", "claude-sonnet-5-5"))
        if self.s.groq_api_key or "groq" in self._clients:
            out.append(ModelSpec("groq", "llama-3.3-70b-versatile"))
        if self.s.openrouter_api_key or "openrouter" in self._clients:
            out.append(ModelSpec("openrouter", "mistralai/mistral-small-3.2"))
        return out

    def available(self) -> bool:
        return bool(self.chain())

    def _client(self, provider: str):
        if provider in self._clients:
            return self._clients[provider]
        if provider == "anthropic":
            import anthropic
            c = anthropic.Anthropic(api_key=self.s.anthropic_api_key)
        else:
            from openai import OpenAI
            keys = {"openai": self.s.openai_api_key, "groq": self.s.groq_api_key, "openrouter": self.s.openrouter_api_key}
            if not keys.get(provider):
                raise AllModelsFailed(f"No API key configured for provider '{provider}'")
            base = (self.s.openai_base_url or None) if provider == "openai" else OPENAI_COMPAT_BASE.get(provider)
            c = OpenAI(api_key=keys[provider], base_url=base, timeout=90, max_retries=1)
        self._clients[provider] = c
        return c

    # ── streaming ───────────────────────────────────────────────────────────
    def stream(self, messages: list[dict], *, tools: list[dict] | None = None, temperature: float | None = 0.7,
               max_tokens: int = 2048, specs: list[ModelSpec] | None = None) -> Iterator[dict]:
        errors: list[str] = []
        for spec in specs or self.chain():
            started = False
            try:
                client = self._client(spec.provider)
                gen = (self._stream_anthropic if spec.provider == "anthropic" else self._stream_openai)(
                    client, spec, messages, tools, temperature, max_tokens)
                yield {"type": "model", "model": str(spec)}
                for ev in gen:
                    started = True
                    yield ev
                return
            except Exception as e:  # noqa: BLE001
                errors.append(f"{spec}: {type(e).__name__}: {str(e)[:160]}")
                log.warning("Model %s failed: %s", spec, e)
                if started:      # text already reached the user: cannot restart on another model
                    raise
        raise AllModelsFailed("; ".join(errors) or "No AI provider is configured")

    def complete(self, messages: list[dict], *, spec: ModelSpec | None = None, json_mode: bool = False,
                 max_tokens: int = 700, temperature: float | None = 0.2) -> str:
        """Non-streaming helper for background jobs (memory extraction, summaries)."""
        specs = [spec] if spec else self.chain()
        errors = []
        for sp in specs:
            try:
                client = self._client(sp.provider)
                if sp.provider == "anthropic":
                    return "".join(ev["text"] for ev in self._stream_anthropic(client, sp, messages, None, temperature, max_tokens)
                                   if ev["type"] == "text")
                kw = self._openai_kwargs(sp, messages, None, temperature, max_tokens, stream=False)
                if json_mode:
                    kw["response_format"] = {"type": "json_object"}
                resp = self._create_with_adapt(client, kw)
                return resp.choices[0].message.content or ""
            except Exception as e:  # noqa: BLE001
                errors.append(f"{sp}: {e}")
                log.warning("complete() via %s failed: %s", sp, e)
        raise AllModelsFailed("; ".join(errors))

    # ── OpenAI-compatible ───────────────────────────────────────────────────
    def _openai_kwargs(self, spec, messages, tools, temperature, max_tokens, stream=True) -> dict:
        kw: dict[str, Any] = {"model": spec.model, "messages": messages, "stream": stream}
        # OpenAI's newer models require max_completion_tokens; other vendors still use max_tokens.
        kw["max_completion_tokens" if spec.provider == "openai" else "max_tokens"] = max_tokens
        if temperature is not None:
            kw["temperature"] = temperature
        if tools:
            kw["tools"] = tools
        return kw

    @staticmethod
    def _create_with_adapt(client, kw: dict):
        """Some models reject temperature / max_tokens names — adapt once and retry."""
        try:
            return client.chat.completions.create(**kw)
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            changed = False
            if "temperature" in msg and "temperature" in kw:
                kw.pop("temperature"); changed = True
            if "max_completion_tokens" in msg and "max_completion_tokens" in kw:
                kw["max_tokens"] = kw.pop("max_completion_tokens"); changed = True
            elif "max_tokens" in msg and "max_tokens" in kw:
                kw["max_completion_tokens"] = kw.pop("max_tokens"); changed = True
            if not changed:
                raise
            return client.chat.completions.create(**kw)

    def _stream_openai(self, client, spec, messages, tools, temperature, max_tokens) -> Iterator[dict]:
        kw = self._openai_kwargs(spec, messages, tools, temperature, max_tokens)
        resp = self._create_with_adapt(client, kw)
        acc: dict[int, dict] = {}
        for chunk in resp:
            if not getattr(chunk, "choices", None):
                continue
            delta = chunk.choices[0].delta
            if getattr(delta, "content", None):
                yield {"type": "text", "text": delta.content}
            for tc in getattr(delta, "tool_calls", None) or []:
                slot = acc.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                if getattr(tc, "id", None):
                    slot["id"] = tc.id
                fn = getattr(tc, "function", None)
                if fn is not None:
                    if getattr(fn, "name", None):
                        slot["name"] += fn.name
                    if getattr(fn, "arguments", None):
                        slot["arguments"] += fn.arguments
        if acc:
            calls = []
            for i in sorted(acc):
                c = acc[i]
                try:
                    args = json.loads(c["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {"_raw": c["arguments"]}
                calls.append({"id": c["id"] or f"call_{i}", "name": c["name"], "arguments": args})
            yield {"type": "tool_calls", "calls": calls}

    # ── Anthropic ───────────────────────────────────────────────────────────
    def _stream_anthropic(self, client, spec, messages, tools, temperature, max_tokens) -> Iterator[dict]:
        system, conv = to_anthropic_messages(messages)
        kw: dict[str, Any] = {"model": spec.model, "max_tokens": max_tokens, "messages": conv}
        if system:
            kw["system"] = system
        if temperature is not None:
            kw["temperature"] = min(1.0, temperature)
        if tools:
            kw["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                            "input_schema": t["function"].get("parameters", {"type": "object", "properties": {}})}
                           for t in tools]
        cur: dict | None = None
        calls: list[dict] = []
        with client.messages.stream(**kw) as stream:
            for ev in stream:
                t = getattr(ev, "type", "")
                if t == "content_block_start" and getattr(ev.content_block, "type", "") == "tool_use":
                    cur = {"id": ev.content_block.id, "name": ev.content_block.name, "json": ""}
                elif t == "content_block_delta":
                    d = ev.delta
                    if getattr(d, "type", "") == "text_delta":
                        yield {"type": "text", "text": d.text}
                    elif getattr(d, "type", "") == "input_json_delta" and cur is not None:
                        cur["json"] += d.partial_json
                elif t == "content_block_stop" and cur is not None:
                    try:
                        args = json.loads(cur["json"] or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    calls.append({"id": cur["id"], "name": cur["name"], "arguments": args})
                    cur = None
        if calls:
            yield {"type": "tool_calls", "calls": calls}


def to_anthropic_messages(messages: list[dict]) -> tuple[str, list[dict]]:
    """Convert OpenAI-style history (system / user / assistant+tool_calls / tool) to Anthropic's format."""
    system_parts: list[str] = []
    out: list[dict] = []

    def push(role: str, blocks: list[dict]):
        if out and out[-1]["role"] == role:        # Anthropic requires alternating roles
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": blocks})

    for m in messages:
        role = m["role"]
        if role == "system":
            system_parts.append(m["content"])
        elif role == "user":
            content = m["content"]
            if isinstance(content, list):          # multimodal (OpenAI image_url parts)
                blocks = []
                for part in content:
                    if part.get("type") == "text":
                        blocks.append({"type": "text", "text": part["text"]})
                    elif part.get("type") == "image_url":
                        url = part["image_url"]["url"]
                        if url.startswith("data:"):
                            head, b64 = url.split(",", 1)
                            blocks.append({"type": "image", "source": {"type": "base64",
                                           "media_type": head[5:].split(";")[0], "data": b64}})
                push("user", blocks)
            else:
                push("user", [{"type": "text", "text": content}])
        elif role == "assistant":
            blocks = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for tc in m.get("tool_calls") or []:
                try:
                    inp = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    inp = {}
                blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["function"]["name"], "input": inp})
            if blocks:
                push("assistant", blocks)
        elif role == "tool":
            push("user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}])
    if out and out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": [{"type": "text", "text": "(conversation start)"}]})
    return "\n\n".join(system_parts), out
