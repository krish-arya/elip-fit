"""Hard rules read from the posting (batch year, CGPA, backlogs, experience) and checked against the candidate.

All code, no model: these are the facts an LLM is most likely to get wrong, and the cheapest to read with regex.
"""

from __future__ import annotations

import re
from datetime import date

from .schemas import Candidate, Eligibility, Job

YEAR = r"20[1-3]\d"
BATCH_WORDS = re.compile(r"\b(batch|pass[- ]?outs?|graduat\w*|class of|graduating)\b", re.I)
CGPA_AFTER = re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s*\+?\s*(?:/\s*10\s*)?(?:c?gpa)\b", re.I)
CGPA_BEFORE = re.compile(r"\bc?gpa\s*(?:of|>=|≥|above|at least|minimum|min\.?|:)?\s*(\d{1,2}(?:\.\d{1,2})?)", re.I)
BACKLOGS = re.compile(r"\bno\s+(?:active\s+|standing\s+)?backlogs?\b", re.I)
EXP_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", re.I)
EXP_MIN = re.compile(r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)|(?:at least|minimum(?: of)?)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", re.I)
DEGREE_WORDS = re.compile(r"\b(b\.?\s?tech|b\.?e\.?|bachelor|m\.?\s?tech|master|degree|university|institute|college|b\.?sc|m\.?sc|mca|bca)\b", re.I)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DATE_RANGE = re.compile(r"\b([A-Za-z]{3})[a-z]*\.?\s+(20\d\d)\s*(?:-|–|to)\s*(?:([A-Za-z]{3})[a-z]*\.?\s+(20\d\d)|(present|current|now))", re.I)


def read_rules(job: Job) -> Eligibility:
    e = Eligibility()
    lines = [ln.strip(" -*•\t") for ln in job.description.splitlines() if ln.strip()]
    for line in lines:
        hit = False
        if BATCH_WORDS.search(line):
            years = sorted({int(y) for y in re.findall(YEAR, line)})
            if years:
                e.batch_years = sorted(set(e.batch_years) | set(years))
                hit = True
        m = CGPA_AFTER.search(line) or CGPA_BEFORE.search(line)
        if m:
            value = float(m.group(1))
            if 4 <= value <= 10:
                e.cgpa_cutoff = value
                hit = True
        if BACKLOGS.search(line):
            e.no_backlogs_required = True
            hit = True
        if e.experience_range is None:
            r = EXP_RANGE.search(line)
            if r:
                e.experience_range = (float(r.group(1)), float(r.group(2)))
                hit = True
            else:
                r = EXP_MIN.search(line)
                if r:
                    low = float(r.group(1) or r.group(2))
                    e.experience_range = (low, 99.0)
                    hit = True
        if hit and line not in e.evidence:
            e.evidence.append(line)
    if job.experience:
        r = EXP_RANGE.search(job.experience)
        if r:
            e.experience_range = (float(r.group(1)), float(r.group(2)))
    return e


def graduation_year(resume: str) -> int | None:
    """Latest year on an education line, e.g. 'B.Tech ... 2023 - 2027' -> 2027."""
    best = None
    for line in resume.splitlines():
        if DEGREE_WORDS.search(line):
            years = [int(y) for y in re.findall(YEAR, line)]
            if years:
                best = max(years) if best is None else max(best, max(years))
    return best


WORK_HEADER = re.compile(r"^\s*(work experience|professional experience|experience|employment|internships?)\s*:?\s*$", re.I)
OTHER_HEADER = re.compile(r"^\s*(projects?|education|skills|technical skills|leadership|activities|extracurriculars?|"
                          r"certifications?|achievements|awards|publications|positions of responsibility|volunteering)\s*:?\s*$", re.I)
NOT_WORK = re.compile(r"\b(president|club|society|volunteer|fest|committee|council|head of|member)\b", re.I)


def _work_lines(resume: str) -> list[str]:
    """Lines of the work section if the resume has one; otherwise every line that isn't clearly a club role."""
    lines = resume.splitlines()
    if any(WORK_HEADER.match(ln) for ln in lines):
        out, inside = [], False
        for ln in lines:
            if WORK_HEADER.match(ln):
                inside = True
            elif OTHER_HEADER.match(ln):
                inside = False
            elif inside:
                out.append(ln)
        return out
    return [ln for ln in lines if not NOT_WORK.search(ln)]


def _months(y: int, m: int) -> int:
    return y * 12 + m


def experience_years(resume: str, today: date | None = None) -> float:
    """Full-time time counts fully; internships count half. Overlapping roles are counted once."""
    today = today or date.today()
    spans: dict[str, list[tuple[int, int]]] = {"intern": [], "full": []}
    for line in _work_lines(resume):
        for m in DATE_RANGE.finditer(line):
            m1 = MONTHS.get(m.group(1).lower()[:3])
            if not m1:
                continue
            start = _months(int(m.group(2)), m1)
            if m.group(5):
                end = _months(today.year, today.month)
            else:
                m2 = MONTHS.get((m.group(3) or "").lower()[:3])
                if not m2:
                    continue
                end = _months(int(m.group(4)), m2)
            kind = "intern" if re.search(r"intern|trainee", line, re.I) else "full"
            spans[kind].append((start, end + 1))
    total = 0.0
    for kind, weight in (("intern", 0.5), ("full", 1.0)):
        merged: list[list[int]] = []
        for s, e in sorted(spans[kind]):
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        total += weight * sum(e - s for s, e in merged)
    return round(total / 12, 1)


def check(job: Job, resume: str, candidate: Candidate, today: date | None = None) -> Eligibility:
    e = read_rules(job)
    grad = candidate.graduation_year or graduation_year(resume)
    if e.batch_years and grad:
        e.batch_ok = grad in e.batch_years
        if not e.batch_ok:
            e.blockers.append(f"Open to the {', '.join(map(str, e.batch_years))} batch; you graduate in {grad}.")
    if e.cgpa_cutoff is not None and candidate.cgpa is not None:
        e.cgpa_ok = candidate.cgpa >= e.cgpa_cutoff
        if not e.cgpa_ok:
            e.blockers.append(f"Needs a CGPA of {e.cgpa_cutoff:g}; yours is {candidate.cgpa:g}.")
    if e.no_backlogs_required and candidate.has_backlogs:
        e.blockers.append("Needs no backlogs.")
    if e.experience_range:
        years = candidate.experience_years if candidate.experience_years is not None else experience_years(resume, today)
        e.experience_ok = years >= e.experience_range[0] - 0.25
    return e
