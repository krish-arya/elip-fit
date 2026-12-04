"""Run the fit explainer over a set of jobs and print a before/after table against Elip's labels.

    python scripts/eval.py                       # data/private: your 10 Elip picks + resume, real model calls
    python scripts/eval.py --offline             # no API key needed: code-written reasons, $0
    python scripts/eval.py --jobs path.json --resume path.txt

Writes results/eval.md. Jobs file: a JSON list of objects with title, company, description, location,
experience, job_type, and optionally elip_label and my_label (your own hand label, for the agreement check).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.llm import openai_llm  # noqa: E402
from app.pipeline import explain_fit  # noqa: E402
from app.schemas import Candidate, FitRequest, Job  # noqa: E402

JOB_FIELDS = ("title", "company", "description", "location", "experience", "job_type")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=str(ROOT / "data/private/jobs/elip_picks.json"))
    ap.add_argument("--resume", default=str(ROOT / "data/private/resume.txt"))
    ap.add_argument("--offline", action="store_true", help="skip the model; code-written reasons only")
    ap.add_argument("--runs", type=int, default=1, help="repeat each job to check answers don't change")
    ap.add_argument("--graduation-year", type=int)
    ap.add_argument("--cgpa", type=float)
    args = ap.parse_args()

    jobs = json.loads(Path(args.jobs).read_text(encoding="utf-8"))
    resume = Path(args.resume).read_text(encoding="utf-8")
    llm = None if args.offline else openai_llm()
    if llm is None and not args.offline:
        sys.exit("OPENAI_API_KEY is not set. Set it, or run with --offline.")
    settings = Settings()
    candidate = Candidate(graduation_year=args.graduation_year, cgpa=args.cgpa)

    rows, total_cost, total_calls, failures, latencies = [], 0.0, 0, 0, []
    agree = labelled = strong = stable = 0
    for j in jobs:
        req = FitRequest(resume=resume, job=Job(**{k: j.get(k, "") for k in JOB_FIELDS}), candidate=candidate)
        results = []
        for _ in range(args.runs):
            t0 = time.perf_counter()
            results.append(explain_fit(req, llm, settings))
            latencies.append(time.perf_counter() - t0)
        r = results[0]
        stable += all(x.verdict == r.verdict and x.score == r.score for x in results)
        for x in results:
            total_cost += x.usage.cost_usd
            total_calls += x.usage.model_calls
            failures += x.usage.quote_failures
        strong += r.verdict == "strong"
        if j.get("my_label"):
            labelled += 1
            agree += j["my_label"].strip().lower().replace(" ", "_") == r.verdict
        missing = ", ".join(m.skill for m in r.missing_skills if m.importance == "required")[:60] or "-"
        rows.append(f"| {j.get('company', '')} | {j.get('title', '')} | {j.get('elip_label', '-')} | **{r.verdict}** | "
                    f"{r.score} | {missing} | {len(r.reasons)} | ${r.usage.cost_usd:.5f} |")

    n = len(jobs)
    lines = [
        "| Company | Role | Elip's label | This API | Score | Missing (required) | Verified reasons | Cost |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        *rows,
        "",
        f"- Jobs: {n} · runs each: {args.runs} · model calls: {total_calls}",
        f"- Rated strong: {strong} of {n}" + (f" · Elip rated {sum(1 for j in jobs if 'strong' in j.get('elip_label', '').lower())} strong" if any('elip_label' in j for j in jobs) else ""),
        f"- Unverified reasons rejected by the quote check: {failures} (none reached the output)",
        f"- Same answer on every run: {stable} of {n}",
        f"- Total cost: ${total_cost:.4f} · average per job: ${total_cost / max(n * args.runs, 1):.5f}",
        f"- Slowest call: {max(latencies):.1f}s",
    ]
    if labelled:
        lines.append(f"- Agrees with my hand labels: {agree} of {labelled}")
    out = "\n".join(lines)
    print(out)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "eval.md").write_text(out + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
