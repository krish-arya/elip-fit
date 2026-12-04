"""POST /fit, step by step (see the flow diagram in the README):

1. Seen before?            -> return the cached result, $0
2. Code: skills, eligibility, score
3. Eligible?               -> if not, return with code-written reasons, no model call
4. Trim inputs to the parts that matter
5. Cheapest model writes the reasons
6. Every quote checked against the posting -> retry, then the fallback model
7. Cache and return, with cost_usd
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Callable

from . import eligibility as elig
from .cache import LRUCache, request_key
from .config import Settings, cost_usd
from .llm import LLMResult
from .prompt import build_messages, retry_note
from .quotes import claim_ok, quote_in
from .schemas import Eligibility, FitRequest, FitResponse, MissingSkill, Reason, Usage
from .scoring import score
from .skills import candidate_skills, find_skills, job_skills
from .trim import trim_job, trim_resume

log = logging.getLogger(__name__)

LLMCall = Callable[[str, list[dict], int], LLMResult]


def _job_sources(req: FitRequest) -> list[str]:
    j = req.job
    return [j.description, j.location, j.experience, j.job_type, j.title, j.company]


def _line_for(skill: str, description: str) -> str | None:
    """The first posting line that names a skill: used as guaranteed-true evidence."""
    for raw in description.splitlines():
        line = raw.strip(" -*•\t")
        if line and skill in find_skills(line, fuzzy=False):
            sentences = re.split(r"(?<=[.!?])\s+", line)
            for s in sentences:
                if skill in find_skills(s, fuzzy=False):
                    return s[:240]
    return None


def code_reasons(req: FitRequest, matched: list[str], missing: list, blockers: list[str], evidence: list[str]) -> list[Reason]:
    """Reasons written by code from the posting's own lines. Used when ineligible, when no API key is set,
    or when the model fails every attempt. Always verified, never wrong, a bit plain."""
    out: list[Reason] = []
    for blocker in blockers:
        word = "gpa" if "CGPA" in blocker else "backlog" if "backlog" in blocker else "20"
        line = next((ln for ln in evidence if word in ln.lower()), None)
        if line:
            out.append(Reason(claim=blocker, evidence=line))
    for skill in matched[:2]:
        line = _line_for(skill, req.job.description)
        if line:
            out.append(Reason(claim=f"The posting asks for {skill}, which is on your resume.", evidence=line))
    for m in missing[:1]:
        if m.importance == "required" and not m.skill.startswith("One of"):
            line = _line_for(m.skill, req.job.description)
            if line:
                out.append(Reason(claim=f"{m.skill} is asked for, and your resume doesn't show it.", evidence=line))
    return out[:4]


def _suggestions_from_code(missing: list) -> list[str]:
    return [f"If you have used {m.skill}, name it on your resume: this posting asks for it."
            for m in missing if m.importance == "required"][:3]


def _check(data: dict, req: FitRequest) -> tuple[list[Reason], list[dict]]:
    good, bad = [], []
    sources = _job_sources(req)
    for r in data.get("reasons", [])[:4]:
        claim, ev = str(r.get("claim", "")).strip(), str(r.get("evidence", "")).strip()
        if not quote_in(ev, req.job.description):
            bad.append({"evidence": ev, "why": "not found in the posting"})
        elif not claim_ok(claim, *sources, req.resume):
            bad.append({"evidence": ev, "why": "claim adds a place or number the posting doesn't state"})
        else:
            good.append(Reason(claim=claim, evidence=ev))
    return good, bad


@dataclass
class Prepared:
    verdict: str
    score: int
    matched: list[str]
    missing: list[MissingSkill]
    eligibility: Eligibility
    messages: list[dict] | None  # None when ineligible: no model call needed


def prepare(req: FitRequest, settings: Settings, today: date | None = None) -> Prepared:
    """Everything before the model call. Pure code, free, deterministic."""
    have = candidate_skills(req.resume)
    singles, groups = job_skills(req.job.description)
    eligibility = elig.check(req.job, req.resume, req.candidate, today)
    total, verdict, matched, missing = score(singles, groups, have, eligibility)
    if eligibility.blockers:
        return Prepared(verdict, total, matched, missing, eligibility, None)
    wanted = set(singles) | {s for g, _ in groups for s in g}
    facts = {
        "verdict": verdict, "score": total, "matched_skills": matched,
        "missing_skills": [m.model_dump() for m in missing],
        "eligibility_notes": eligibility.evidence,
        "cgpa_cutoff_unchecked": eligibility.cgpa_cutoff if eligibility.cgpa_ok is None else None,
    }
    messages = build_messages(trim_resume(req.resume, wanted, settings.resume_chars), req.job.title, req.job.company,
                              trim_job(req.job.description, settings.job_chars), facts)
    return Prepared(verdict, total, matched, missing, eligibility, messages)


def explain_fit(req: FitRequest, llm: LLMCall | None, settings: Settings | None = None,
                cache: LRUCache | None = None, today: date | None = None) -> FitResponse:
    settings = settings or Settings()
    key = request_key(req.model_dump(), settings.model if llm else "code-only")

    # 1. Seen before?
    if cache is not None and (hit := cache.get(key)):
        resp = FitResponse.model_validate(hit)
        resp.usage = Usage(cache_hit=True)
        return resp

    # 2-4. Code: skills, eligibility, score, trimmed prompt
    p = prepare(req, settings, today)
    verdict, total, matched, missing, eligibility = p.verdict, p.score, p.matched, p.missing, p.eligibility
    usage = Usage()

    def finish(reasons: list[Reason], suggestions: list[str], cacheable: bool = True) -> FitResponse:
        resp = FitResponse(verdict=verdict, score=total, matched_skills=matched, missing_skills=missing,
                           eligibility=eligibility, reasons=reasons, resume_suggestions=suggestions[:3], usage=usage)
        if cache is not None and cacheable:
            cache.put(key, resp.model_dump())
        return resp

    # 3. Eligible? If not, or if there's no model to call, code writes the reasons.
    if p.messages is None or llm is None:
        reasons = code_reasons(req, matched, missing, eligibility.blockers, eligibility.evidence)
        return finish(reasons, [] if eligibility.blockers else _suggestions_from_code(missing))
    messages = p.messages

    # 5-6. Model writes reasons; quotes checked; retry, then fallback model
    attempts = [settings.model] * (1 + settings.retries_before_fallback) + [settings.fallback_model]
    best: list[Reason] = []
    suggestions: list[str] = []
    model_error = False
    for model in attempts:
        try:
            result = llm(model, messages, settings.max_output_tokens)
        except Exception as err:  # bad key, outage, rate limit: answer from code instead of failing the request
            log.warning("model call failed (%s): %s", model, err)
            model_error = True
            break
        usage.model_calls += 1
        if model not in usage.models:
            usage.models.append(model)
        usage.tokens_in += result.tokens_in
        usage.tokens_cached += result.tokens_cached
        usage.tokens_out += result.tokens_out
        usage.cost_usd = round(usage.cost_usd + cost_usd(model, result.tokens_in, result.tokens_cached, result.tokens_out), 6)

        good, bad = _check(result.data, req)
        usage.quote_failures += len(bad)
        if len(good) > len(best):
            best = good
            suggestions = [str(s) for s in result.data.get("resume_suggestions", []) if str(s).strip()]
        if len(good) >= 2 or (good and not bad):  # enough verified reasons: drop any bad ones, don't pay for a retry
            break
        messages = messages + [{"role": "assistant", "content": str(result.data)}, retry_note(bad or
                                [{"evidence": "", "why": "no reasons returned"}])]

    # 7. Return what passed. If nothing did, code-written reasons stand in: never an unverified one.
    if not best:
        best = code_reasons(req, matched, missing, [], [])
    # A model failure isn't cached, so the next request tries the model again.
    return finish(best, suggestions or _suggestions_from_code(missing), cacheable=not model_error)
