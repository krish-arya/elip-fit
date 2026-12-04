"""Same test set through OpenAI's Batch API at half price (results within 24 hours, usually much sooner).

    python scripts/batch_eval.py submit      # writes results/batch_id.txt
    python scripts/batch_eval.py collect     # once the batch is done: checks every quote, writes results/batch_eval.md

Batch runs make one attempt per job (no retry loop), so the report shows how often the first answer
passes the quote check on its own: a good measure of prompt quality.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openai import OpenAI  # noqa: E402

from app.config import Settings, cost_usd  # noqa: E402
from app.pipeline import _check, prepare  # noqa: E402
from app.prompt import SCHEMA  # noqa: E402
from app.schemas import FitRequest, Job  # noqa: E402

JOBS = ROOT / "data/private/jobs/elip_picks.json"
RESUME = ROOT / "data/private/resume.txt"
OUT = ROOT / "results"
JOB_FIELDS = ("title", "company", "description", "location", "experience", "job_type")


def _requests() -> list[tuple[str, FitRequest]]:
    resume = RESUME.read_text(encoding="utf-8")
    return [(j.get("id") or str(i), FitRequest(resume=resume, job=Job(**{k: j.get(k, "") for k in JOB_FIELDS})))
            for i, j in enumerate(json.loads(JOBS.read_text(encoding="utf-8")))]


def submit() -> None:
    settings, client = Settings(), OpenAI()
    OUT.mkdir(exist_ok=True)
    lines = []
    for job_id, req in _requests():
        p = prepare(req, settings)
        if p.messages is None:
            continue  # ineligible: answered by code, nothing to send
        body = {"model": settings.model, "messages": p.messages, "max_completion_tokens": settings.max_output_tokens,
                "response_format": {"type": "json_schema", "json_schema": {"name": "fit_explanation", "strict": True, "schema": SCHEMA}}}
        if not settings.model.startswith("gpt-5"):
            body["temperature"] = 0
        lines.append(json.dumps({"custom_id": job_id, "method": "POST", "url": "/v1/chat/completions", "body": body}))
    path = OUT / "batch_input.jsonl"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    file = client.files.create(file=path.open("rb"), purpose="batch")
    batch = client.batches.create(input_file_id=file.id, endpoint="/v1/chat/completions", completion_window="24h")
    (OUT / "batch_id.txt").write_text(batch.id)
    print(f"Submitted {len(lines)} requests as {batch.id}. Run 'collect' when it's done.")


def collect() -> None:
    settings, client = Settings(), OpenAI()
    batch = client.batches.retrieve((OUT / "batch_id.txt").read_text(encoding="utf-8").strip())
    if batch.status != "completed":
        sys.exit(f"Batch status: {batch.status}. Try again later.")
    by_id = dict(_requests())
    rows, total, first_try_ok = [], 0.0, 0
    for raw in client.files.content(batch.output_file_id).text.splitlines():
        item = json.loads(raw)
        resp = item["response"]["body"]
        usage = resp["usage"]
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        cost = cost_usd(settings.model, usage["prompt_tokens"], cached, usage["completion_tokens"]) / 2  # batch = half price
        total += cost
        data = json.loads(resp["choices"][0]["message"]["content"] or "{}")
        good, bad = _check(data, by_id[item["custom_id"]])
        first_try_ok += not bad
        rows.append(f"| {item['custom_id']} | {len(good)} | {len(bad)} | ${cost:.5f} |")
    out = "\n".join(["| Job | Verified reasons | Rejected | Cost (batch) |", "| --- | --- | --- | --- |", *rows, "",
                     f"- Passed the quote check on the first try: {first_try_ok} of {len(rows)}",
                     f"- Total: ${total:.4f}"])
    print(out)
    (OUT / "batch_eval.md").write_text(out + "\n", encoding="utf-8")


if __name__ == "__main__":
    {"submit": submit, "collect": collect}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
