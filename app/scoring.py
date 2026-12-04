"""Score and verdict, calculated in code so the same input always gets the same answer."""

from __future__ import annotations

from .schemas import Eligibility, MissingSkill
from .skills import SOFT_SKILLS

REQUIRED_POINTS = 70
NICE_POINTS = 15
EXPERIENCE_POINTS = 15
STRONG_AT = 80
GOOD_AT = 60

Unit = frozenset  # one skill, or a one-of group; satisfied if the candidate has any member


def _weight(unit: Unit) -> float:
    return 0.5 if all(s in SOFT_SKILLS for s in unit) else 1.0


def _coverage(units: list[Unit], have: set[str]) -> float | None:
    total = sum(_weight(u) for u in units)
    if not total:
        return None
    return sum(_weight(u) for u in units if u & have) / total


def _label(unit: Unit) -> str:
    return next(iter(unit)) if len(unit) == 1 else "One of: " + ", ".join(sorted(unit))


def score(singles: dict[str, str], groups: list[tuple[frozenset[str], str]], have: set[str],
          eligibility: Eligibility) -> tuple[int, str, list[str], list[MissingSkill]]:
    units = [(frozenset([s]), imp) for s, imp in singles.items()] + list(groups)
    required = [u for u, imp in units if imp == "required"]
    nice = [u for u, imp in units if imp == "nice_to_have"]

    req_cov = _coverage(required, have)
    nice_cov = _coverage(nice, have)
    if req_cov is None:  # posting names no skills we recognise: stay neutral
        req_cov = 0.5
    if nice_cov is None:
        nice_cov = req_cov

    exp_points = EXPERIENCE_POINTS if eligibility.experience_ok in (True, None) else EXPERIENCE_POINTS / 3
    total = round(REQUIRED_POINTS * req_cov + NICE_POINTS * nice_cov + exp_points)

    if eligibility.blockers:
        verdict = "not_eligible"
    elif total >= STRONG_AT:
        verdict = "strong"
    elif total >= GOOD_AT:
        verdict = "good"
    else:
        verdict = "stretch"

    matched = sorted({s for u, _ in units for s in u if s in have})
    missing = [MissingSkill(skill=_label(u), importance="required") for u in sorted(required, key=_label) if not u & have]
    missing += [MissingSkill(skill=_label(u), importance="nice_to_have") for u in sorted(nice, key=_label) if not u & have]
    return total, verdict, matched, missing
