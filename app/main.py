"""HTTP API: POST /fit, plus a one-page demo at /.

Run:  uvicorn app.main:app --reload
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .cache import LRUCache
from .config import Settings
from .llm import openai_llm
from .pipeline import explain_fit
from .schemas import FitRequest, FitResponse

ROOT = Path(__file__).resolve().parent.parent
settings = Settings()
cache = LRUCache(settings.cache_size)
llm = openai_llm()  # None without OPENAI_API_KEY: the API still answers, with code-written reasons

app = FastAPI(
    title="Fit Explainer",
    version="1.0.0",
    description="How well a candidate fits a job, with every reason quoted from the posting.",
)


@app.post("/fit", response_model=FitResponse)
def fit(req: FitRequest) -> FitResponse:
    return explain_fit(req, llm, settings, cache)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "model": settings.model if llm else "code-only", "fallback": settings.fallback_model}


@app.get("/sample")
def sample() -> dict:
    data = ROOT / "data" / "sample"
    return {"resume": (data / "resume.txt").read_text(), "job": json.loads((data / "job.json").read_text())}


@app.get("/", include_in_schema=False)
def demo() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")
