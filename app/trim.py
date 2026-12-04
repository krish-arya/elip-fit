"""Cut the model's input down to what matters, the biggest input-token saving.

The job keeps its requirement lines; the resume keeps the lines that mention a skill the job wants.
"""

from __future__ import annotations

from .skills import find_skills

KEEP_WORDS = ("experience", "year", "degree", "graduat", "batch", "cgpa", "backlog", "location", "remote", "hybrid",
              "on-site", "onsite", "must", "required", "screen", "good to have", "preferred", "skills")


def _clip(lines: list[str], limit: int) -> str:
    out, used = [], 0
    for line in lines:
        if used + len(line) + 1 > limit:
            break
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)


def trim_job(description: str, limit: int) -> str:
    lines = [ln.strip() for ln in description.splitlines() if ln.strip()]
    if sum(len(ln) + 1 for ln in lines) <= limit:
        return "\n".join(lines)
    keep = [ln for ln in lines if find_skills(ln, fuzzy=False) or any(w in ln.lower() for w in KEEP_WORDS)]
    return _clip(keep or lines, limit)


def trim_resume(resume: str, wanted: set[str], limit: int) -> str:
    lines = [ln.strip() for ln in resume.splitlines() if ln.strip()]
    if sum(len(ln) + 1 for ln in lines) <= limit:
        return "\n".join(lines)
    header = lines[:3]  # name, location, education usually come first
    relevant = [ln for ln in lines[3:] if set(find_skills(ln, fuzzy=False)) & wanted]
    return _clip(header + relevant, limit)
