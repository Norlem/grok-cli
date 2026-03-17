"""Direct xAI API client — no OpenAI wrapper, talks to api.x.ai natively."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import AsyncIterator, Iterator

import httpx

from .config import Config, XAI_API_BASE


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class StreamChunk:
    content: str = ""
    reasoning: str = ""
    finish_reason: str | None = None
    usage: Usage | None = None


class GrokClient:
    """Synchronous + streaming client for xAI's Grok API."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self._http = httpx.Client(
            base_url=XAI_API_BASE,
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
        )

    def _build_payload(
        self,
        messages: list[dict],
        *,
        stream: bool = False,
        override_model: str | None = None,
        override_temp: float | None = None,
    ) -> dict:
        payload: dict = {
            "model": override_model or self.config.model,
            "messages": messages,
            "temperature": override_temp if override_temp is not None else self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }

        # xAI live search — unique to Grok
        if self.config.live_search:
            payload["search_parameters"] = {"mode": "auto"}

        # Reasoning effort for models that support it (grok-3-mini)
        if self.config.reasoning_effort and "mini" in (override_model or self.config.model):
            payload["reasoning_effort"] = self.config.reasoning_effort

        if stream:
            payload["stream_options"] = {"include_usage": True}

        return payload

    def complete(
        self,
        messages: list[dict],
        *,
        override_model: str | None = None,
        override_temp: float | None = None,
    ) -> tuple[str, Usage]:
        """Non-streaming completion. Returns (content, usage)."""
        payload = self._build_payload(
            messages, stream=False,
            override_model=override_model, override_temp=override_temp,
        )
        resp = self._http.post("/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()

        content = data["choices"][0]["message"].get("content", "")
        raw_usage = data.get("usage", {})
        usage = Usage(
            prompt_tokens=raw_usage.get("prompt_tokens", 0),
            completion_tokens=raw_usage.get("completion_tokens", 0),
            total_tokens=raw_usage.get("total_tokens", 0),
        )
        return content, usage

    def stream(
        self,
        messages: list[dict],
        *,
        override_model: str | None = None,
        override_temp: float | None = None,
    ) -> Iterator[StreamChunk]:
        """Streaming completion. Yields chunks as they arrive."""
        payload = self._build_payload(
            messages, stream=True,
            override_model=override_model, override_temp=override_temp,
        )

        with self._http.stream("POST", "/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                chunk = StreamChunk()
                choice = data.get("choices", [{}])[0]
                delta = choice.get("delta", {})
                chunk.content = delta.get("content", "")
                chunk.reasoning = delta.get("reasoning_content", "")
                chunk.finish_reason = choice.get("finish_reason")

                if "usage" in data and data["usage"]:
                    raw = data["usage"]
                    chunk.usage = Usage(
                        prompt_tokens=raw.get("prompt_tokens", 0),
                        completion_tokens=raw.get("completion_tokens", 0),
                        total_tokens=raw.get("total_tokens", 0),
                    )

                yield chunk

    def list_models(self) -> list[str]:
        """Fetch available models from xAI."""
        try:
            resp = self._http.get("/models")
            resp.raise_for_status()
            data = resp.json()
            return sorted([m["id"] for m in data.get("data", [])])
        except Exception:
            from .config import AVAILABLE_MODELS
            return AVAILABLE_MODELS

    def close(self) -> None:
        self._http.close()
