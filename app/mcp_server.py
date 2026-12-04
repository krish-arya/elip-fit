"""MCP server: the same fit explainer as a tool that Claude, ChatGPT or any MCP client can call.

Local (Claude Desktop, Cursor):   python -m app.mcp_server
Remote (streamable HTTP):         MCP_TRANSPORT=streamable-http python -m app.mcp_server

The chat app's own model decides when to call the tool; the tool makes at most one cheap gpt-4o-mini call
(two more only if the quote check fails), exactly like POST /fit. Results share the same cache.
"""

from __future__ import annotations

import os
from typing import Optional

from mcp.server.fastmcp import FastMCP

from .cache import LRUCache
from .config import Settings
from .llm import openai_llm
from .pipeline import explain_fit as run
from .schemas import Candidate, FitRequest, Job

settings = Settings()
cache = LRUCache(settings.cache_size)
llm = openai_llm()

mcp = FastMCP("fit-explainer")


@mcp.tool()
def explain_fit(
    resume: str,
    job_title: str,
    job_description: str,
    company: str = "",
    location: str = "",
    experience: str = "",
    graduation_year: Optional[int] = None,
    cgpa: Optional[float] = None,
) -> dict:
    """Explain how well a candidate fits a job.

    Returns a verdict (strong, good, stretch or not_eligible), a 0-100 score, matched and missing skills,
    eligibility rules read from the posting (batch year, CGPA, backlogs, experience), and 2-4 reasons.
    Every reason's evidence is an exact quote from the job description, checked by code, so it can be
    shown to the user as-is. Pass the full job description text, not a summary.
    """
    req = FitRequest(
        resume=resume,
        job=Job(title=job_title, company=company, description=job_description, location=location, experience=experience),
        candidate=Candidate(graduation_year=graduation_year, cgpa=cgpa),
    )
    return run(req, llm, settings, cache).model_dump()


if __name__ == "__main__":
    mcp.run(transport=os.getenv("MCP_TRANSPORT", "stdio"))
