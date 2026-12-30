# AI CV Builder & Optimizer

Four AI agents write a CV for one job, **without inventing a single fact**. If the user never said it, it is not on
the CV: missing information becomes a question, never a guess.

| | |
| --- | --- |
| **Website** | https://cv-builder-web-tkf8.onrender.com |
| **API documentation** | https://cv-builder-api-h6bj.onrender.com/docs |

- **Path A, build from scratch:** paste a job ad, answer an interview of at most 12 questions, check your facts,
  download the CV.
- **Path B, optimise a CV:** upload a CV and a job ad. See the gaps, answer questions about them, and get the new
  CV with a change log and the ATS score before and after.
- Both give PDF and DOCX in two templates, an optional cover letter, and a log of what every agent did.

![A finished CV with its reports and the agent activity](docs/evidence/result-page.png)

**More:** [design and reasons](DESIGN.md) · [evaluation](EVAL.md) · [six sample CVs](samples/README.md) ·
[evidence for guardrails and edge cases](docs/evidence/README.md) · [AI usage](docs/AI_USAGE.md)

## The agents

```mermaid
flowchart TD
    S([Start session<br/>JD + optional CV]) --> R{Guardrails + router<br/>code}
    R -- JD only: Path A --> JA[Analyst · job step<br/>Haiku → JobProfile]
    R -- JD + CV: Path B --> P[Analyst · job ∥ CV steps<br/>Haiku → JobProfile + CandidateProfile]
    P --> G[Analyst · gap step<br/>Haiku → GapReport + FitAssessment<br/>+ ATS score before, code]
    JA --> I[Interviewer<br/>Sonnet, one question per turn]
    G --> I
    I -- interrupt() --> U([User answers])
    U -- resume from checkpoint --> I
    I -- no open slot left,<br/>12 questions or 3 off-topic --> PR([Profile review<br/>user confirms facts])
    PR --> W[Writer<br/>Sonnet, cites fact_ids]
    W --> FC[Fact-Checker<br/>layer 1 code + layer 2 Sonnet]
    FC -- unsupported / overstated,<br/>rewrites < 2 --> W
    FC -- all supported, or<br/>rewrite limit → drop + log --> A[ATS scorer + change log<br/>code]
    A --> X[Render PDF + DOCX<br/>ReportLab + python-docx]
    A -. only if the user asks .-> WL[Writer · cover letter<br/>Sonnet, cites fact_ids]
    WL --> FL[Fact-Checker<br/>the same two layers]
    FL -- failing, rewrites < 2 --> WL
    FL -- supported or dropped --> X
```

| Agent | Job | Model |
| --- | --- | --- |
| Analyst | Reads the job ad and the CV, finds the gaps | Claude Haiku 5.5 |
| Interviewer | Asks one question at a time about what this job needs | Claude Sonnet 5.5 |
| Writer | Writes each line from confirmed facts and names the facts it used | Claude Sonnet 5.5 |
| Fact-Checker | Compares each line with those facts, without seeing the Writer's reasoning | Code rules, then Claude Sonnet 5.5 |

The router, the ATS score, the change log and the rendering are plain code: they must give the same result every
time. The graph saves its state in PostgreSQL after each step, so an interview survives a restart.

## Does it work?

Measured on 16 invented cases (second run; all runs and every mistake are in [EVAL.md](EVAL.md)):

| | Four agents | One agent |
| --- | ---: | ---: |
| Lines flagged as not true | 2 of 338 (0.6%) | 1 of 231 (0.4%) |
| Original employers, titles, dates and degrees kept (Path B) | 100% | 83% |
| Facts found in the interview (Path A) | 92% | 70% |
| Cost per CV | $0.088 | $0.079 |

By the rule fixed before the run, **the single agent wins by one line**, which is too little to prove anything. The
product keeps four agents because the check must be independent of the writing, because no date or title gets
lost, and because each step can be tested alone. The target of 0% was missed.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/), Node.js 24, a PostgreSQL database (a free [Neon](https://neon.com)
project works) and an Anthropic API key.

```bash
git clone https://github.com/abidroid/cv-builder.git
cd cv-builder
uv sync
cp .env.example .env              # then fill in the values below
uv run alembic upgrade head       # creates the tables
uv run fastapi dev app/main.py    # http://127.0.0.1:8000/docs
```

In a second terminal:

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev                       # http://localhost:3000
```

On Windows, start the API with exactly this command: the database driver needs the event loop that the server uses
in reload mode. `requirements.txt` holds the same pinned packages for installs without uv.

### Configuration

Only four values are needed. [`.env.example`](.env.example) lists all settings with their defaults, and
`app/config.py` is the only place that reads them.

| Variable | Needed for |
| --- | --- |
| `DATABASE_URL` | The app. On Neon use the direct address, without `-pooler` |
| `ANTHROPIC_API_KEY` | The agents |
| `JWT_SECRET` | Login tokens. Create one: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CORS_ORIGINS` | The address of the website; the default fits local use |
| `TEST_DATABASE_URL` | Database tests. **Use a separate database: its tables are emptied** |
| `OPENAI_API_KEY` | The judge of the evaluation |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Tracing and the monitoring report |

## Tests

```bash
uv run pytest -v                  # about 460 tests, no model calls, no cost
uv run pytest -m live -v          # 14 tests with real models, a few cents
uv run ruff check .
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

Without `TEST_DATABASE_URL` the database tests are skipped. The [notebooks](notebooks) try each agent alone and then
the whole graph; their outputs are saved. The approach is explained in DESIGN.md, section 11.

## Evaluation

```bash
uv run python -m evals.run --config all                                       # everything, about $3
uv run python -m evals.run --config multi_agent --cases a01_marketing_standard b01_plain_data_analyst --out try
uv run python -m evals.make_samples                                           # writes samples/ again, free
```

Results go to `evals/results/<date>/`. A second start continues where the first one stopped and pays only for what is
missing.

## Monitoring

Every session is one trace in Langfuse, with all texts masked. `uv run python -m monitoring.report` writes
latency, tokens, cost per CV and error rate per agent and path: see the
[report](docs/evidence/monitoring-report.md) and the [dashboard](docs/evidence/monitoring-dashboard.png).

## Deployment

[`render.yaml`](render.yaml) describes both parts for Render: the API as a Python web service, the website as static
files. In Render choose *New → Blueprint*, pick the repository and enter the secrets. Migrations run before each
deploy, and every merge into `main` is deployed.

## Project structure

```text
app/            the API: routes -> services -> graph -> agents
  agents/       one module per agent, prompts/ with versioned prompt files
  graph.py      the order of the steps, the loops and their limits
  truth.py      the Fact-Checker's code rules
  parsing/      PDF, DOCX, TXT, scanned pages and web pages to text
  rendering/    one document to PDF and DOCX
frontend/       the website (Next.js, static export)
evals/          golden cases, simulated candidate, judge, single-agent baseline, results
monitoring/     Langfuse dashboard and report
notebooks/      each agent alone, then the full graph
tests/          unit, graph and API tests
samples/        six CVs with their inputs
docs/           evidence, AI usage, requirements, plan, learning log
```

## Known limits

- Zero fabrication is the target, not a guarantee: 0.3% to 0.6% of the lines were flagged in our runs. The user can
  click each line to see the fact behind it.
- The ATS score of an existing CV rises little, because a missing skill stays missing. It can even fall
  ([EVAL.md](EVAL.md), section 12).
- CVs and questions are in English. Urdu and Arabic script cannot be printed.
- Text inside Word text boxes is not read, and job pages that need JavaScript must be pasted as text.
- Sessions are deleted after 7 days.
