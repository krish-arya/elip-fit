import json
from pathlib import Path

import pytest

from app.llm import LLMResult
from app.schemas import FitRequest, Job

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"


@pytest.fixture
def job() -> Job:
    return Job(**json.loads((SAMPLE / "job.json").read_text()))


@pytest.fixture
def resume() -> str:
    return (SAMPLE / "resume.txt").read_text()


@pytest.fixture
def request_(job, resume) -> FitRequest:
    return FitRequest(resume=resume, job=job)


class FakeLLM:
    """Returns scripted answers in order and records every call, like a tiny OpenAI."""

    def __init__(self, *answers: dict, tokens_in: int = 1200, tokens_out: int = 300):
        self.answers = list(answers)
        self.calls: list[str] = []
        self.tokens_in, self.tokens_out = tokens_in, tokens_out

    def __call__(self, model, messages, max_tokens):
        self.calls.append(model)
        data = self.answers[min(len(self.calls) - 1, len(self.answers) - 1)]
        return LLMResult(data=data, model=model, tokens_in=self.tokens_in, tokens_cached=0, tokens_out=self.tokens_out)


GOOD = {
    "reasons": [
        {"claim": "You've already built FastAPI services, which is the core of this job.",
         "evidence": "Build backend services in Python with FastAPI."},
        {"claim": "Your PostgreSQL work matches their database needs.",
         "evidence": "Design PostgreSQL schemas and write efficient SQL."},
        {"claim": "Kafka is a bonus they mention that your resume doesn't show.",
         "evidence": "Kafka or RabbitMQ."},
    ],
    "resume_suggestions": ["Put 'REST APIs' in your skills line; you built them at Example Labs."],
}

# The kind of answer Elip's chat gave: a made-up location and a quote the posting doesn't contain.
MUMBAI = {
    "reasons": [
        {"claim": "The role is in Mumbai and on-site.", "evidence": "This role is based in Mumbai, on-site."},
        {"claim": "They want 3 years of Kafka.", "evidence": "3+ years of Kafka experience."},
    ],
    "resume_suggestions": [],
}


@pytest.fixture
def fake():
    return FakeLLM
