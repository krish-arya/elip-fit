"""The only code that talks to OpenAI. Everything else can run, and be tested, without an API key."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Callable, Protocol

from .prompt import SCHEMA


@dataclass
class LLMResult:
    data: dict
    model: str
    tokens_in: int
    tokens_cached: int
    tokens_out: int


class LLM(Protocol):
    def __call__(self, model: str, messages: list[dict], max_tokens: int) -> LLMResult: ...


def openai_llm() -> Callable[[str, list[dict], int], LLMResult] | None:
    """Returns a caller backed by the OpenAI SDK, or None if no key is set (the API then answers with code-only reasons)."""
    if not os.getenv("OPENAI_API_KEY"):
        return None
    from openai import BadRequestError, OpenAI

    client = OpenAI()

    def call(model: str, messages: list[dict], max_tokens: int) -> LLMResult:
        kwargs = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": max_tokens,
            "response_format": {"type": "json_schema", "json_schema": {"name": "fit_explanation", "strict": True, "schema": SCHEMA}},
        }
        if model.startswith("gpt-5"):
            kwargs["reasoning_effort"] = "minimal"  # keep hidden reasoning tokens (billed as output) near zero
        else:
            kwargs["temperature"] = 0
        try:
            resp = client.chat.completions.create(**kwargs)
        except BadRequestError:
            kwargs.pop("reasoning_effort", None)
            kwargs.pop("temperature", None)
            resp = client.chat.completions.create(**kwargs)
        usage = resp.usage
        cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0) or 0
        content = resp.choices[0].message.content or "{}"
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            data = {"reasons": [], "resume_suggestions": []}
        return LLMResult(data=data, model=model, tokens_in=usage.prompt_tokens, tokens_cached=cached,
                         tokens_out=usage.completion_tokens)

    return call
