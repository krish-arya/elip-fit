"""Request and response shapes for POST /fit."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Verdict = Literal["strong", "good", "stretch", "not_eligible"]


class Job(BaseModel):
    title: str
    company: str = ""
    description: str = Field(..., description="Full job posting text")
    location: str = ""
    experience: str = Field("", description='Posting\'s own field, e.g. "0-2 years"')
    job_type: str = ""


class Candidate(BaseModel):
    """Optional facts the resume may not state clearly. Anything left empty is read from the resume."""

    graduation_year: Optional[int] = None
    cgpa: Optional[float] = None
    has_backlogs: Optional[bool] = None
    experience_years: Optional[float] = None


class FitRequest(BaseModel):
    resume: str = Field(..., min_length=50)
    job: Job
    candidate: Candidate = Candidate()


class MissingSkill(BaseModel):
    skill: str
    importance: Literal["required", "nice_to_have"]


class Eligibility(BaseModel):
    batch_years: list[int] = []
    batch_ok: Optional[bool] = None
    cgpa_cutoff: Optional[float] = None
    cgpa_ok: Optional[bool] = None
    no_backlogs_required: bool = False
    experience_range: Optional[tuple[float, float]] = None
    experience_ok: Optional[bool] = None
    blockers: list[str] = []
    evidence: list[str] = Field([], description="Lines of the posting the rules were read from")


class Reason(BaseModel):
    claim: str
    evidence: str = Field(..., description="Exact quote from the job posting")
    verified: bool = True


class Usage(BaseModel):
    model_calls: int = 0
    models: list[str] = []
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    cache_hit: bool = False
    quote_failures: int = 0


class FitResponse(BaseModel):
    verdict: Verdict
    score: int = Field(..., ge=0, le=100)
    matched_skills: list[str]
    missing_skills: list[MissingSkill]
    eligibility: Eligibility
    reasons: list[Reason]
    resume_suggestions: list[str]
    usage: Usage
