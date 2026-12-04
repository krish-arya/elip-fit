"""Prompt for the one model call. Order matters for cost: the fixed instructions come first, then the resume
(the same across all of one user's jobs), then the job. OpenAI bills a repeated prefix of 1,024+ tokens at the
cached-input rate, so a user checking several jobs pays less from the second job on.
"""

from __future__ import annotations

import json

SYSTEM = """You explain how well a candidate fits a job. The verdict, score, matched skills, missing skills and
eligibility were already calculated by code. Do not change, recalculate or argue with them. Your job is only to explain.

Rules:
1. Write 2 to 4 reasons. Each reason has a short "claim" and an "evidence" field.
2. "evidence" must be copied word for word from the JOB POSTING text: one sentence or bullet, or a part of one.
   Never paraphrase, shorten with "...", or quote the resume. Evidence that is not in the posting is thrown away.
3. A claim must not mention any location, salary, number of years or date unless that exact fact is in the evidence.
4. Cover the strongest matches and the most important gap. Write in plain, direct English, second person ("you").
5. Write up to 3 "resume_suggestions": concrete edits to the resume for THIS job, such as surfacing a matched skill
   that is buried, or naming a tool already used. Only suggest adding a skill if the resume shows the candidate used
   it. Never invent experience.
6. Return JSON only."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["reasons", "resume_suggestions"],
    "properties": {
        "reasons": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["claim", "evidence"],
                "properties": {"claim": {"type": "string"}, "evidence": {"type": "string"}},
            },
        },
        "resume_suggestions": {"type": "array", "items": {"type": "string"}},
    },
}


def build_messages(resume: str, job_title: str, company: str, job_text: str, facts: dict) -> list[dict]:
    user = (
        f"RESUME:\n{resume}\n\n"
        f"JOB POSTING ({job_title}{' at ' + company if company else ''}):\n{job_text}\n\n"
        f"CALCULATED BY CODE (do not change):\n{json.dumps(facts, ensure_ascii=False)}"
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def retry_note(rejected: list[dict]) -> dict:
    bad = "\n".join(f'- "{r.get("evidence", "")}" ({r.get("why", "not found")})' for r in rejected)
    return {
        "role": "user",
        "content": "These reasons were rejected because their evidence is not word for word in the JOB POSTING, "
                   f"or the claim adds a fact the posting doesn't state:\n{bad}\n"
                   "Write the reasons again. Copy evidence exactly from the posting.",
    }
