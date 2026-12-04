"""Settings from environment variables, plus the price table used for cost reporting."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

try:  # optional: load a local .env file
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

# USD per 1M tokens: (input, cached input, output). Checked December 2026; update when OpenAI changes prices.
PRICES: dict[str, tuple[float, float, float]] = {
    "gpt-4o-mini": (0.15, 0.075, 0.60),
    "gpt-5-mini": (0.25, 0.025, 2.00),
    "gpt-5-nano": (0.05, 0.05, 0.40),  # cached rate not confirmed; billed here at the full input rate
}


@dataclass(frozen=True)
class Settings:
    model: str = field(default_factory=lambda: os.getenv("FIT_MODEL", "gpt-4o-mini"))
    fallback_model: str = field(default_factory=lambda: os.getenv("FIT_FALLBACK_MODEL", "gpt-5-mini"))
    max_output_tokens: int = field(default_factory=lambda: int(os.getenv("FIT_MAX_OUTPUT_TOKENS", "800")))
    retries_before_fallback: int = field(default_factory=lambda: int(os.getenv("FIT_RETRIES", "1")))
    job_chars: int = field(default_factory=lambda: int(os.getenv("FIT_JOB_CHARS", "2500")))
    resume_chars: int = field(default_factory=lambda: int(os.getenv("FIT_RESUME_CHARS", "2000")))
    cache_size: int = field(default_factory=lambda: int(os.getenv("FIT_CACHE_SIZE", "5000")))


def cost_usd(model: str, tokens_in: int, tokens_cached: int, tokens_out: int) -> float:
    price_in, price_cached, price_out = PRICES.get(model, PRICES["gpt-4o-mini"])
    fresh = max(tokens_in - tokens_cached, 0)
    return (fresh * price_in + tokens_cached * price_cached + tokens_out * price_out) / 1_000_000
