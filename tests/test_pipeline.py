from datetime import date

from app.cache import LRUCache
from app.config import Settings, cost_usd
from app.pipeline import explain_fit
from app.schemas import Candidate, FitRequest

from .conftest import GOOD, MUMBAI

TODAY = date(2026, 12, 4)
S = Settings(model="gpt-4o-mini", fallback_model="gpt-5-mini", retries_before_fallback=1)


def test_one_cheap_call_when_the_answer_checks_out(request_, fake):
    llm = fake(GOOD)
    resp = explain_fit(request_, llm, S, today=TODAY)
    assert llm.calls == ["gpt-4o-mini"]
    assert len(resp.reasons) == 3 and all(r.verified for r in resp.reasons)
    assert resp.usage.cost_usd == round(cost_usd("gpt-4o-mini", 1200, 0, 300), 6)


def test_mumbai_style_answer_is_rejected_then_retried(request_, fake):
    llm = fake(MUMBAI, GOOD)
    resp = explain_fit(request_, llm, S, today=TODAY)
    assert llm.calls == ["gpt-4o-mini", "gpt-4o-mini"]
    assert resp.usage.quote_failures == 2
    assert not any("Mumbai" in r.claim or "Mumbai" in r.evidence for r in resp.reasons)


def test_fallback_model_after_two_failures(request_, fake):
    llm = fake(MUMBAI, MUMBAI, GOOD)
    resp = explain_fit(request_, llm, S, today=TODAY)
    assert llm.calls == ["gpt-4o-mini", "gpt-4o-mini", "gpt-5-mini"]
    assert resp.usage.models == ["gpt-4o-mini", "gpt-5-mini"]
    assert len(resp.reasons) == 3


def test_never_returns_an_unverified_reason(request_, fake):
    llm = fake(MUMBAI)  # every attempt is wrong
    resp = explain_fit(request_, llm, S, today=TODAY)
    assert len(llm.calls) == 3
    assert resp.reasons, "code-written reasons stand in"
    for r in resp.reasons:
        assert r.evidence in request_.job.description


def test_ineligible_job_never_calls_the_model(job, resume, fake):
    llm = fake(GOOD)
    req = FitRequest(resume=resume, job=job, candidate=Candidate(graduation_year=2028))
    resp = explain_fit(req, llm, S, today=TODAY)
    assert resp.verdict == "not_eligible"
    assert llm.calls == [] and resp.usage.cost_usd == 0
    assert "2028" in resp.reasons[0].claim


def test_cache_makes_repeat_requests_free(request_, fake):
    llm, cache = fake(GOOD), LRUCache()
    first = explain_fit(request_, llm, S, cache, today=TODAY)
    second = explain_fit(request_, llm, S, cache, today=TODAY)
    assert llm.calls == ["gpt-4o-mini"]
    assert second.usage.cache_hit and second.usage.cost_usd == 0
    assert second.reasons == first.reasons


def test_works_without_an_api_key(request_):
    resp = explain_fit(request_, None, S, today=TODAY)
    assert resp.usage.model_calls == 0 and resp.reasons
    assert all(r.evidence in request_.job.description for r in resp.reasons)


def test_model_error_falls_back_to_code_and_is_not_cached(request_):
    calls = []

    def broken(model, messages, max_tokens):
        calls.append(model)
        raise RuntimeError("401: API key expired")

    cache = LRUCache()
    resp = explain_fit(request_, broken, S, cache, today=TODAY)
    assert calls == ["gpt-4o-mini"], "an error stops the retry loop"
    assert resp.reasons and all(r.evidence in request_.job.description for r in resp.reasons)
    assert explain_fit(request_, broken, S, cache, today=TODAY).usage.cache_hit is False
