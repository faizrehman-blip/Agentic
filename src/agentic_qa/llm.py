"""Anthropic LLM client wrapper (sync + streaming)."""
from __future__ import annotations
import json
from typing import AsyncIterator
from anthropic import AsyncAnthropic
from .config import settings
from .logging_setup import logger


_client: AsyncAnthropic | None = None


def get_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic(api_key=settings.anthropic_api_key)
    return _client


async def complete_json(system: str, user: str) -> tuple[str, dict[str, int]]:
    """Get a single JSON-formatted completion. Returns (text, token_usage)."""
    client = get_client()
    msg = await client.messages.create(
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    usage = {"prompt": msg.usage.input_tokens, "completion": msg.usage.output_tokens}
    logger.info("llm_call", model=settings.llm_model, **usage)
    return text, usage


async def stream_text(system: str, user: str) -> AsyncIterator[str]:
    """Stream final-answer text tokens for SSE responses."""
    client = get_client()
    async with client.messages.stream(
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        async for chunk in stream.text_stream:
            yield chunk


def extract_json(text: str) -> dict:
    """Pull the first {...} JSON object out of an LLM response."""
    text = text.strip()
    # Strip code fences if present
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
        text = text.strip()
        if text.startswith("json"):
            text = text[4:].strip()
    # Find outermost JSON object
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"No JSON object found in LLM output: {text[:200]}")
    return json.loads(text[start : end + 1])
