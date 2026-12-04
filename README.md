# Fit Explainer

An API and MCP tool that tells a candidate how well they fit a job. Every reason it gives quotes the job posting, and code checks that quote before the reason is shown, so it can't state a wrong fact.

Built in one afternoon after using [Elip](https://tryelip.ai) end to end, as a drop-in piece for its job panel.

**Live demo:** https://elip-fit.vercel.app · API docs: https://elip-fit.vercel.app/docs

## What I found in Elip

| | Problem | Screenshot |
| --- | --- | --- |
| 1 | Chat said the Apple job "lists its location as Mumbai"; the job card says Hyderabad. | ![location mismatch](docs/screenshots/01-location-mismatch.png) |
| 2 | "Strong fit" on 6 of 10 picks, with no reason shown for the label. | |
| 3 | Profile shows raw `**markdown**` asterisks. A front-end fix, not covered here. | ![raw markdown](docs/screenshots/02-raw-markdown.png) |
| 4 | A finished interview still shows "Add to calendar", and "Needs you" stays at 0. | ![past interview](docs/screenshots/03-past-interview.png) |

This repo fixes 1 and 2.

## How it works

```mermaid
flowchart TD
    A[Resume + job arrive] --> B{Seen before?}
    B -- yes --> B1[Return cached result: $0]
    B -- no --> C[Code: skills, eligibility, score]
    C --> D{Eligible?}
    D -- no --> D1[Return not eligible: no model call]
    D -- yes --> E[Trim to the matching parts]
    E --> F[gpt-4o-mini writes the reasons]
    F --> G{Quotes in posting?}
    G -- "no: retry once, then gpt-5-mini" --> F
    G -- yes --> H[Cache and return, with cost_usd]
```

- **Code decides; the model explains.** Skill matching, the batch/CGPA/backlog/experience rules and the score are all code, so the same input always gets the same verdict. The model only writes the reasons, and can't change the verdict.
- **Every reason is checked.** The `evidence` field must appear word for word in the posting. A claim also can't mention a place, a number or a number of years that the posting or resume doesn't contain. An answer like "the role is in Mumbai" for a Hyderabad job is thrown away and retried. If every attempt fails, code-written reasons take its place, so an unchecked reason is never returned.
- **Skill matching understands how postings are written.** "ReactJS", "React.js" and "React" are one skill. "Java, Python, C++, or Go" means any one of them. "Good to have" sections count less. Next.js on a resume implies React.

## Results on my 10 Elip picks

The verdicts and scores come from code, so they're the same with or without the model.

| Company | Role | Elip | This API | Score | Missing (required) |
| --- | --- | --- | --- | --- | --- |
| Apple | Junior Fullstack Engineer - ETS | Strong fit | **strong** | 91 | Java |
| Apple | Software Engineer - AI & Data Platforms | Fair fit | **stretch** | 15 | AWS, CI/CD, Kubernetes, Terraform |
| Microsoft | Software Developer | Strong fit | **good** | 76 | Data structures and algorithms, Git |
| Celonis | Associate Technology Consultant | Worth a look | **good** | 72 | Consulting, Process mining, Stakeholder management |
| Salesforce | Software Engineering AMTS | Strong fit | **good** | 65 | LLM coding assistants, Telemetry and metrics |
| Alaan | SDE Intern | Strong fit | **strong** | 91 | Git |
| Applied Materials | SW Applications Engineer | Good fit | **strong** | 85 | - |
| Visa | SW Engineer (Python, Kafka, GenAI) | Strong fit | **good** | 78 | Kafka, LangChain, LangGraph, Problem solving |
| Avendus | Technology - Intern | Strong fit | **strong** | 83 | Cloud security, Monitoring |
| yellow.ai | SDE Intern | Good fit | **stretch** | 50 | Agile methodologies, Data structures and algorithms, Java, Product development |

- 4 of 10 rated strong (Elip: 6), and each one says what's missing.
- Salesforce's "2027 graduation, 7 CGPA, no backlogs" rules are read and checked: the batch matches, and the API asks for a CGPA to check the cutoff.
- The same verdict and score on 3 runs of every job.
- Measured on gpt-4o-mini (4 Dec 2026, 10 jobs × 3 runs, 33 model calls): **$0.0066 in total, $0.00022 per job**. Full table in [`results/eval.md`](results/eval.md).
- The quote check threw out 9 reasons whose quote wasn't in the posting. None of them reached the output.
- One uncached call takes 2.8 s (median), 3.4 s at p90 and 5.5 s at worst; the worst cases are calls that needed a retry. A repeat request comes from the cache in under 20 ms at $0.
- If the OpenAI call fails (bad key, outage), `/fit` still answers with code-written reasons, and that answer isn't cached.

## Cost

One call is about 1,200–3,000 input tokens and 300–700 output tokens.

| Model | Price per 1M tokens (in / out) | Cost per call | Role |
| --- | --- | --- | --- |
| gpt-5-nano | $0.05 / $0.40 | ~$0.0004 | Try on the test set; make it the default if it passes |
| gpt-4o-mini | $0.15 / $0.60 | ~$0.0009 | Default |
| gpt-5-mini | $0.25 / $2.00 | ~$0.0022 | Fallback after two failed quote checks |

How the bill stays low:

- Ineligible jobs, repeat requests and requests without a key never reach the model.
- Inputs are trimmed to the job's requirement lines and the resume lines that match them.
- The prompt starts with the fixed instructions, then the resume, then the job. OpenAI bills a repeated prefix at the cached rate, so a user checking several jobs pays less from the second job on.
- The output is capped at 800 tokens and returned as JSON only.
- If 2 or more reasons pass, any that fail are dropped rather than paying for a retry.
- Every response reports `tokens_in`, `tokens_out` and `cost_usd`.
- `scripts/batch_eval.py` runs the test set through the Batch API at half price.

At Elip's scale (an estimate): 10,000 users opening 2 job explanations a day is 20,000 calls, about $12–17 a day on gpt-4o-mini before caching. Explaining a job only when the user opens it, not for every pick shown, is the biggest saving.

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env              # add OPENAI_API_KEY
uvicorn app.main:app --reload     # demo page: http://localhost:8000, API docs: /docs
pytest                            # 24 tests, no API key needed
python scripts/eval.py            # your jobs: data/private/jobs/*.json + data/private/resume.txt
```

To deploy on Vercel: `vercel link`, add `OPENAI_API_KEY` with `vercel env add`, then `vercel deploy --prod`. `index.py` is the entry point. The cache is per instance there, so a repeat request after a cold start calls the model again.

Without `OPENAI_API_KEY` the API still answers, with reasons written by code from the posting's own lines.

```bash
curl -X POST localhost:8000/fit -H 'Content-Type: application/json' -d '{
  "resume": "…plain-text resume…",
  "job": {"title": "Backend Engineer Intern", "company": "Acme", "location": "Hyderabad", "description": "…full posting…"},
  "candidate": {"graduation_year": 2027, "cgpa": 8.1}
}'
```

The response has `verdict`, `score`, `matched_skills`, `missing_skills`, `eligibility`, `reasons` (each with `claim` and its quoted `evidence`), `resume_suggestions` and `usage`.

## Use it from Claude or ChatGPT (MCP)

`app/mcp_server.py` exposes the same pipeline as an `explain_fit` tool. Add it to Claude Desktop's `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "fit-explainer": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/elip-fit",
      "env": {"OPENAI_API_KEY": "sk-..."}
    }
  }
}
```

Then ask: "Here's my resume and this job posting. How well do I fit?" For a hosted server, run `MCP_TRANSPORT=streamable-http python -m app.mcp_server`.

## Proposal: an Elip MCP server

Elip has no public API or MCP server today. Job seekers already spend hours in ChatGPT and Claude, so an Elip MCP server would put Elip's picks and tracker inside those apps.

| Tool | What it does |
| --- | --- |
| `search_picks` | Today's picks for the signed-in user, with fit labels |
| `get_job` | Full details for one job |
| `explain_fit` | This repo: verdict and quoted reasons |
| `save_job` | Save a job to the Tracker |
| `update_application` | Move a Tracker card (applied, interview, offer, closed) |
| `tailor_resume` | Start a tailored resume for a job |

Each user signs in with OAuth, so a tool only ever sees that user's data. `explain_fit` works today. The rest would sit on Elip's existing endpoints.

## What's next

- **Referral outreach API**: rank people at the company by relevance (same team or role, same college) and draft a LinkedIn note under the character limit.
- **Interview prep and follow-up API**: questions drawn from the candidate's own resume, a practice mode, and after the interview, a thank-you email draft and a Tracker update.

## Layout

```
app/
  skills.py        skill dictionary (~150 skills), one-of groups, implied skills
  eligibility.py   batch year, CGPA, backlogs, experience (internships count half)
  scoring.py       score and verdict
  quotes.py        quote check and claim check
  trim.py          input trimming
  prompt.py        prompt and JSON schema
  llm.py           the only code that calls OpenAI
  pipeline.py      the flow above
  main.py          FastAPI: POST /fit, demo page
  mcp_server.py    MCP tool
static/index.html  demo page
scripts/           eval.py, batch_eval.py
tests/             24 tests with a fake model, including the "Mumbai" case
data/sample/       a made-up job and resume
data/private/      your real jobs and resume (git-ignored)
```
