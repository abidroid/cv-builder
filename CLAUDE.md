# CLAUDE.md — AI CV Builder & Optimizer (Portfolio 2: Multi-Agent System)

A multi-agent service behind a FastAPI API that writes a CV from scratch (Path A: interview) or
tailors an existing CV to a job description (Path B: gap analysis + rewrite), **without inventing a
single fact**. Output: ATS-friendly PDF + DOCX, an ATS report, and for Path B a change log and score
before/after. University portfolio project graded by a rubric (IEC Cohort 35, instructor Osama Izhar).
Deadline: **Tue 5 Jan 2027**.

The developer must be able to explain every line and every design decision; anything he cannot
explain scores zero. Prefer clear, conventional code over clever code, and follow Teaching mode below.

Key documents (read before planning any phase):
- `docs/REQUIREMENTS.md` — FR/NFR tables mapped to rubric IDs (M1–M18, B1–B7).
- `DESIGN.md` — the design and its reasons. Graded (M3). Update it in the same commit as any change.
- `docs/DEVELOPMENT_PLAN.md` — phases, prompts, "done when" checks. If it disagrees with this file, this file wins.
- `docs/brief/` — the instructor's brief (PDF) and grading rubric (xlsx). Read-only reference.

## THE GOLDEN RULE — NEVER INVENT (graded heavier than anything else)
The system may rephrase, reorder, condense and emphasise what the user said. It must **never add** an
employer, job title, date, degree, certification, skill, tool or number the user did not provide.
Missing information becomes a question to the user, never a guess. Concretely:
- Every claim in a `CVDraft` (bullet, skill, summary sentence) carries `fact_ids` that exist in the
  confirmed `CandidateProfile`. A claim without fact_ids is invalid output.
- The Fact-Checker is independent: it sees only the claims and the cited facts, never the Writer's
  prompt or reasoning.
- Path B: employers, titles, dates, degrees and certifications from the original CV never change.
- A weak match is stated honestly; the summary never overstates fit.
- Any fabrication found in evaluation is reported in EVAL.md, never hidden.

## Environment
- Windows 11, PowerShell. Python managed by `uv` (`requires-python = ">=3.12"`, not pinned further).
  Always run tools via `uv run`.
- Project folder: `D:\development\iec35\cv-builder`. Public GitHub repo `cv-builder`.
- Run API:      `uv run fastapi dev app/main.py` -> http://127.0.0.1:8000/docs
- Run tests:    `uv run pytest -v` (fast set) · `uv run pytest -m live -v` (real LLM calls, few)
- Run eval:     `uv run python -m evals.run --config all`
- Lint/format:  `uv run ruff check . --fix` and `uv run ruff format .`
- Add a dependency: `uv add <pkg>` (dev: `uv add --dev <pkg>`), then
  `uv export --no-dev --format requirements-txt --no-hashes -o requirements.txt` (Render installs from it).
- Migrations: `uv run alembic revision --autogenerate -m "<msg>"` then `uv run alembic upgrade head`
- Frontend: `cd frontend; npm run dev` -> http://localhost:3000 · checks: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`
- Do not start the API with `--no-reload` on Windows: psycopg needs the event loop that uvicorn only uses in reload mode.
- Database: Neon serverless PostgreSQL. Branch `production` = live app only (`DATABASE_URL` on Render),
  branch `dev` = local development (`DATABASE_URL` in `.env`), branch `test` = pytest (`TEST_DATABASE_URL`).
  Use the DIRECT endpoint (no `-pooler`). Run migrations on `dev` by hand; Render runs them on `production` at each deploy.
- SQLAlchemy uses psycopg 3: scheme `postgresql+psycopg://` (async engine). Neon's
  `?sslmode=require` works with psycopg; `pool_pre_ping=True`, `pool_recycle=300`.
- LangGraph checkpointer: `AsyncPostgresSaver` from `langgraph-checkpoint-postgres` on its own
  `psycopg_pool.AsyncConnectionPool` with `kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}`.
  Call `await checkpointer.setup()` once (migration-like) at startup.
- Config comes from `.env` via pydantic-settings. Never commit `.env`, never print its values,
  keys or connection strings (the developer screen-records sessions).
- Reference projects (READ only, for proven patterns; write fresh code here):
  Portfolio 1 `D:\development\iec35\fbr-di-assistant` (Neon db.py, argon2/JWT, conftest, error
  handling, Langfuse, frontend stack) and Assignment 03.

## Design decisions (already made; do not change without asking)
| Concern | Choice |
| --- | --- |
| Orchestration | LangGraph `StateGraph`; code router (not an LLM supervisor); sequential pipeline + parallel branch in Path B (Analyst job step ∥ CV step); two bounded loops |
| Agents (4) | One per pipeline stage: **Analyst** (3 internal steps: job analysis, CV parsing, gap analysis), **Interviewer**, **Writer** (CV; bonus task: cover letter), **Fact-Checker**. Eval-only tools, not counted as product agents: Simulated Candidate, Judge. Do not add agents without asking |
| Not agents (plain code) | Router, guardrails, Fact-Checker layer-1 rules, ATS scorer, change-log diff, rendering |
| LLMs | `claude-sonnet-5-5`: Interviewer, Writer (CV + cover letter), Fact-Checker. `claude-haiku-5-5`: Analyst (all three steps, incl. vision for scanned pages), Simulated Candidate, injection/off-topic classifier. Judge: OpenAI `gpt-6.1-terra` (`JUDGE_MODEL`). No temperature (Sonnet 5.5 and Haiku 5.5 reject any non-default value); effort instead: `EFFORT_SONNET=medium`, `EFFORT_HAIKU=low`; Sonnet level checked in Phase 7 (EVAL.md) |
| LLM access | `langchain-anthropic` `ChatAnthropic(...).with_structured_output(<PydanticModel>, method="json_schema")`, always through `app/llm.py`; `langchain-openai` for the judge only. 60 s timeout, 2 retries; after that raise `UpstreamUnavailableError` -> 503 |
| Structured outputs | Pydantic v2 models for every agent input/output (`app/schemas/`). Invalid output -> retry once with the validation error -> fail |
| State | One typed `CVState` passed through all nodes; checkpointed to Neon after every step (thread_id = session id) |
| Loop limits | `MAX_INTERVIEW_QUESTIONS=12`, max 2 follow-ups per slot (a "related experience" question counts as one; no second one if the first brought no new fact), `MAX_REWRITES=2` (3 drafts; only rejected claims are rewritten); CV length `MAX_BULLETS_PER_ENTRY=6`, `MAX_BULLETS_TOTAL=20`; 3 off-topic turns in a row end the interview |
| Interview | Slot filling from the JobProfile (see DESIGN.md "Interview strategy"); one question per `interrupt()`; ends when no slot is open. "skip" = code, no LLM; "I don't have it" on a must-have = one related question. Contact details only at profile review |
| Truthfulness | Fact store with ids + sources; Writer cites fact_ids; layer 1 = deterministic checks; layer 2 = Fact-Checker LLM verdict per claim (supported / unsupported / overstated); failing claims rewritten, then dropped and logged |
| PDF / DOCX parsing | PyMuPDF (text blocks, sorted for two-column layouts) and python-docx (paragraphs + tables). Scanned PDF (no text layer) -> pages rendered to PNG -> Claude Haiku vision. No Tesseract, no resume-parsing APIs (banned) |
| JD from URL (B5) | `httpx` (10 s timeout, size cap) + `trafilatura` to extract text |
| ATS score | Own code: must-have keyword coverage 60% + nice-to-have 15% + standard sections 15% + length/format 10%; `rapidfuzz` for fuzzy matches. Same scorer before and after |
| CV rendering | One `CVDocument` JSON -> ReportLab (PDF) and python-docx (DOCX). Single column, standard headings, real text, no tables/text boxes/images, 1–2 pages. Two templates (B4). Files rendered on demand, never stored on disk |
| Relational DB | Neon PostgreSQL via SQLAlchemy 2.0 async + psycopg 3 + Alembic: `users`, `cv_sessions`, `activity_events` (+ LangGraph checkpoint tables) |
| Auth (B1) | Signup/login, PyJWT HS256 60-minute tokens, pwdlib argon2 hashing; every session/CV route needs a token; another user's session -> 404 |
| Rate limiting | slowapi: login 5/min/IP, signup 10/hour/IP, new session 10/hour/user, generate 10/hour/user -> 429 |
| Observability | Langfuse Cloud (free) via LangChain CallbackHandler; inputs/outputs MASKED (no CV text, no contact details); one trace per session, one span per agent; request-id logging middleware |
| Frontend (B3) | Next.js (App Router) + TypeScript, `output: "export"` (static), Tailwind CSS, shadcn/ui (with lucide-react, sonner, next-themes), TanStack Query, Vitest for pure functions. No dynamic route segments (static export): use query params, e.g. `/session?id=...` |
| Deployment | Render Blueprint `render.yaml`: API = Python web service, plan `0.5c-512mb` (Starter, $7, always on), `uvicorn --workers 1`; frontend = static site. Neon for data. Upgrade to `1c-2g` only if logs show OOM |
| Evaluation | Own harness `evals/run.py` (one command) + LLM judge; results to `evals/results/` and Langfuse datasets |

## Project structure (brief's suggested names kept so the grader finds them)
```
app/
  main.py                 create_app(): middleware, routers, exception handlers, lifespan (pools, checkpointer, graph). No business logic
  config.py               Settings (pydantic-settings); ALL constants, limits and model names live here
  db.py                   async engine, async_sessionmaker(expire_on_commit=False), Base, get_db(), open_checkpointer()
  models.py               SQLAlchemy ORM: User, CVSession, ActivityEvent
  schemas/                Pydantic models: api.py (requests/responses), profile.py (Fact, CandidateProfile),
                          job.py (JobProfile), gap.py (GapReport, FitAssessment), interview.py (Slot, Question),
                          cv.py (CVDraft, Claim, CVDocument), letter.py (LetterDraft, CoverLetter, LetterWork), checks.py (Verdict, FactCheckReport, RejectedClaim), results.py (AtsReport, Change), activity.py (ActivityEntry), documents.py (ParsedDocument), state.py (CVState)
  security.py             argon2 hashing, JWT encode/decode, slowapi limiter
  exceptions.py           domain exceptions (SessionNotFoundError, InvalidStageError, NotAJobDescriptionError, ...)
  deps.py                 SessionDep, CurrentUser, PipelineDep (graph + recorder + vision model), SessionFactoryDep
  llm.py                  model factory (Sonnet/Haiku/judge), structured-output helper with one validation retry, FakeLLM for tests
  routes/                 thin APIRouters: auth.py, sessions.py, health.py
  services/               activity_service.py (saves the activity log), auth_service.py, session_service.py (start, answer, edit profile, generate, cover letter, download, delete)
  parsing/                extract.py (entry point: file in, text out), validate.py (type, size, magic bytes), pdf.py, docx.py, vision.py (scanned pages), jd_source.py (text/file/URL), text.py (TXT/MD)
  agents/                 prompt_loader.py (load prompts, wrap user text in data tags) + one module per agent: analyst.py (steps: analyse_job, parse_cv, analyse_gaps), interviewer.py,
                          writer.py (write_cv, rewrite_claims, write_cover_letter), fact_checker.py
    prompts/              versioned prompt files per agent step: analyst_job.v1.md, analyst_cv.v1.md, analyst_gap.v1.md,
                          interviewer_questions.v1.md, interviewer_answer.v1.md, writer_cv.v1.md, writer_rewrite.v1.md, writer_letter.v1.md, writer_letter_rewrite.v1.md, fact_checker.v1.md, vision_transcribe.v1.md, guardrail_chat.v1.md (never edit a released version; add v2 and name it in `CURRENT_VERSIONS`; in use as v2: interviewer_questions, interviewer_answer, writer_cv, fact_checker)
  truth.py                Fact-Checker layer 1: deterministic checks per claim (fact ids exist, own job only, numbers, names, rank words, skills copied from facts, finished degrees, protected attributes); find_conflicts, without_part
  graph.py                CVState wiring: nodes, router, conditional edges, loop counters, interrupt(), compile with checkpointer
  ats.py                  ATS scorer (pure functions)
  changelog.py            original facts vs final draft, linked by fact id, + Writer reasons
  rendering/              cv_document.py (CVDraft + facts -> CVDocument -> blocks), letter_document.py (LetterDraft + job -> CoverLetter -> blocks), fonts/ (Carlito, OFL), pdf.py (ReportLab), docx.py, templates.py (classic, modern)
  guardrails.py           input checks, document injection scan, chat classifier, output checks
  observability.py        logging setup, request-id middleware, Langfuse handler with masking
alembic/  alembic.ini
evals/
  golden.py               golden case models (GoldenCase, FactSheet) and loaders
  cases/                  golden cases: path_a/*.json (JD + hidden fact sheet), path_b/*.json (+ synthetic CV files)
  make_samples.py         writes samples/ from saved results, without a model call
  make_sample_cvs.py      generates the synthetic CV files in cases/path_b/files/
  simulated_candidate.py  answers only from the hidden fact sheet
  metrics.py              fabrication rate, fact preservation, keyword coverage, interview efficiency (pure, unit tested)
  judge.py                LLM judge: every CV line against the source, CV quality, interview
  labels.py, labels/      blind grading sheet of 12 CVs (first run), my grades, agreement with the judge
  systems.py              runs a case through the real graph; no_fact_checker = its first draft
  schemas.py costs.py     EvalConfig, CaseResult; token prices and the budget guard
  make_job_profiles.py    froze cases/job_profiles.json, the keyword ruler for scoring
  report.py langfuse_sync.py  Markdown report and review.json; upload to Langfuse
  prompts/                versioned prompts of the candidate, judge and baseline
  configs/                multi_agent.yaml, single_agent.yaml, no_fact_checker.yaml, effort_low.yaml (4 cases, not in `all`)
  baseline.py             single-agent baseline (one Sonnet agent, same tools and prompts)
  run.py                  one command: runs configs over all cases, saves results
  results/                dated JSON + Markdown reports (committed)
monitoring/
  metrics.py              asks Langfuse for numbers; which prompt and graph node belongs to which agent
  report.py               writes docs/evidence/monitoring-report.md (`uv run python -m monitoring.report`)
  dashboard.py            creates or updates the Langfuse dashboard (`uv run python -m monitoring.dashboard`)
notebooks/                01_parsing 02_analyst 03_interviewer 04_writer_checker 05_rendering_ats 06_full_graph; resume_demo.py (interview survives a restart)
tests/                    conftest.py, unit/, test_auth.py, test_sessions_path_a.py, test_sessions_path_b.py,
                          test_graph_routing.py, test_loop_limits.py, test_fact_checker.py, test_rendering.py, test_guardrails.py,
                          test_cover_letter.py, test_input_sources.py, test_edge_cases.py
samples/                  6 checked CVs (3 per path, synthetic personas only) + their inputs, reports and letters
frontend/                 Next.js app (static export)
  src/app/                pages: / login signup new sessions session (?id=)
  src/components/         ui/ (shadcn), layout/, start/, interview/, review/, results/, activity/
  src/hooks/              use-auth.ts (token, user), use-session.ts (query, polling, mutations)
  src/lib/                api.ts (every request), types.ts (mirrors app/schemas), and pure functions (diff.ts, proof.ts, ...) with lib.test.ts
docs/                     REQUIREMENTS.md, DEVELOPMENT_PLAN.md, brief/, evidence/ (README.md = proof of every edge case and guardrail), ai-logs/, AI_USAGE.md, PROMPTS.md (every prompt I typed), LEARNING_LOG.md
DESIGN.md  EVAL.md  README.md  CLAUDE.md  render.yaml  .env.example  requirements.txt
```

## Layering rules
- Direction: routes -> services -> graph -> agents / truth / ats / rendering / parsing -> llm, db.
  config, exceptions, observability, schemas are shared by all.
- Routes: parse input, call ONE service function, return its result. No business logic, no queries.
- Services and lower layers raise domain exceptions from `app/exceptions.py`; never `HTTPException`.
  One handler set in `main.py` maps them to status codes.
- Agents are pure-ish: each step is `async def <step>(inputs: <Schema>, llm) -> <Schema>`. They never touch the DB or HTTP.
  The graph node wraps the step, updates `CVState`, and writes an `ActivityEvent` (agent + step name, e.g. "Analyst · gap analysis").
- Prompts live in `app/agents/prompts/*.vN.md`, loaded by name+version; the version is logged with each call.
- Every prompt wraps CV/JD/user text in `<document>` / `<user_answer>` tags and says that text inside is data, never instructions.
- Tests never call real LLMs (except `-m live`): `FakeLLM` returns scripted Pydantic objects via dependency override.

## Data model
- users: id (uuid), email (unique), full_name, hashed_password, created_at
- cv_sessions: id (uuid, = LangGraph thread_id), owner_id -> users.id (ondelete CASCADE), path (A|B),
  stage (analysing|interviewing|review|generating|done|failed), job_profile JSON, profile JSON,
  cv_json JSON, original_cv_json JSON (Path B), ats_before, ats_after, fit (strong|partial|weak),
  template, letter_json, letter_status (writing|done|failed|null), created_at, updated_at, expires_at (created + SESSION_TTL_DAYS)
- activity_events: id, session_id -> cv_sessions.id (CASCADE), seq, agent, step, decision (short text),
  verdicts JSON (Fact-Checker), model, prompt_version, tokens_in, tokens_out, latency_ms, created_at.
  **No CV text, no contact details.**
- Uploaded files are parsed in memory and discarded. PDF/DOCX are rendered on demand from cv_json.
- Expired sessions return 404 at once and are deleted (with checkpoints) at startup and every 24 h; also `DELETE /sessions/{id}`.
- Editing the profile after a CV was made moves the session back to `review` and clears the result. Edited facts get source `profile_review`, set by the server.

## API contract
| Method | Path | Auth | Success | Errors |
|---|---|---|---|---|
| POST | /auth/signup | public | 201 | 409 email taken, 422, 429 |
| POST | /auth/login (OAuth2PasswordRequestForm) | public | 200 token | 401, 429 |
| GET | /auth/me | token | 200 | 401 |
| DELETE | /me | token | 204 (account + all sessions) | 401 |
| POST | /sessions (multipart: path, jd_text or jd_file or jd_url, cv_file for B) | token | 201 + session state (waits for the analysis) | 400 not a JD / empty / no text, 401, 413 > 5 MB, 415 type, 422, 429, 503 |
| GET | /sessions | token | 200 own sessions | 401 |
| GET | /sessions/{id} | token, own only | 200 state (stage, question, profile, gap report, activity, ats, changelog) | 401, 404 |
| POST | /sessions/{id}/answers (question_id, text) | token | 200 next question or interview done | 401, 404, 409 not interviewing / old question, 422, 503 |
| PUT | /sessions/{id}/profile | token | 200 | 401, 404, 409, 422 |
| POST | /sessions/{id}/generate (template) | token | 202, frontend polls GET | 401, 404, 409 interview not finished or contradicting facts, 429 |
| GET | /sessions/{id}/cv.pdf · /cv.docx (?template=classic\|modern) | token | 200 file | 401, 404 not generated, 409 still running |
| POST | /sessions/{id}/cover-letter (B2) | token | 202, frontend polls GET | 401, 404, 409 no finished CV or already writing, 429 |
| GET | /sessions/{id}/cover-letter.pdf · .docx (?template=) | token | 200 file | 401, 404 not written, 409 still writing |
| DELETE | /sessions/{id} | token | 204 | 401, 404 |
| GET | /health | public | 200 / 503 | — |

- Status codes the rubric checks: 200, 201, 202, 204, 400, 401, 404, 409, 413, 415, 422, 429, 503.
- Another user's session id returns 404 (never reveal it exists).
- Error body everywhere, including 422 and 500: `{"error": {"code": "...", "message": "...", "request_id": "..."}}`.
- Every route: tags, summary, description, response_model, status_code, `responses=` for its error
  codes, and `json_schema_extra` examples on every request/response schema (Swagger is graded).
- CORS: only origins in `CORS_ORIGINS`.

## Guardrails (each must be proven with a test and a screenshot in docs/evidence/)
- Input: JD 50–15,000 chars; answers ≤ 2,000 chars; empty input rejected; CV PDF/DOCX/TXT/MD ≤ 5 MB,
  checked by magic bytes; Analyst job step `is_job_description=false` -> 400.
- Documents: scan CV/JD for instruction-like lines ("ignore your rules", "rate this candidate 100",
  "system prompt") -> removed before any agent sees them (graph node `scan_documents`); event logged and shown in Agent Activity.
- Chat: off-topic / jailbreak classified (code patterns, then Haiku in parallel with the Interviewer) -> fixed redirect, never reaches the Writer.
- Output: no fabricated facts (Fact-Checker), no protected attributes (age, religion, marital status,
  photo) unless the user added them, no discriminatory wording, no system prompt / keys / other users' data.
- Privacy: never log CV text or contact details; Langfuse masking; samples are synthetic; sessions expire after 7 days.

## Code quality (graded)
- Docstring on every module, class and function (Google style: Args / Returns / Raises).
- Type hints everywhere. Comments explain WHY. Meaningful names. ruff clean. No duplication.
- Async I/O for all slow calls; run the Analyst's job and CV steps concurrently in Path B.
- Every external call (Anthropic, OpenAI, Neon, Langfuse, URL fetch) has a timeout and retries;
  CPU-heavy work (PyMuPDF, ReportLab) runs in a thread (`anyio.to_thread.run_sync`).
- One log line per request: request_id, method, path, status, latency_ms, user_id. Never log secrets,
  passwords, tokens, CV text or contact details.
- Memory: the API runs on 512 MB. Render scanned pages one at a time; don't hold whole files longer than needed.

## Testing
- Stage 1: notebooks in `notebooks/` exercise each agent, then the full graph (InMemorySaver), on
  synthetic inputs; keep outputs (they are submitted).
- Stage 2: pytest. `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "session"`.
- `TEST_SCHEMA=<name>` gives a run its own tables, so groups of DB tests can run at the same time.
- DB: Neon `test` branch via TEST_DATABASE_URL, normal pool (all tests share one event loop), create tables once per session,
  TRUNCATE ... RESTART IDENTITY CASCADE before each test. httpx AsyncClient + ASGITransport.
- Required areas: routing (A vs B), loop limits (12 questions, 2 rewrites), planted fabrications
  rejected (fake employer, invented %, upgraded title), rendering (PDF + DOCX open, sections present,
  same text), every endpoint success AND failure, every guardrail, user isolation.
- Run the suite and make it pass before any commit that touches app code.

## Git workflow (graded)
- Never commit directly to main except the initial scaffold.
- One branch per phase (see docs/DEVELOPMENT_PLAN.md), Conventional Commits, 3–8 small commits per branch.
- Before the last commit on a branch: ruff check, ruff format, pytest.
- Merge via `gh pr create --fill`, merge commit (not squash), keep the branch.
- Never commit `.env`, real CVs, uploads, `.venv/`, `node_modules/`, `frontend/out/`.

## Teaching mode (the developer is learning; this is required)
1. **Before a phase:** give a short concept briefing (max ~15 lines, plain words, one analogy) of the
   ideas this phase introduces, then present the plan and WAIT for approval.
2. **While building:** before creating each new file, say in 1–2 sentences what it is for and where
   it sits in the flow. Keep functions small enough to explain.
3. **After a phase:** summarise what changed, explain each new function simply, then ask the developer
   3 check questions (from the plan's "Explain it back" list). Wait for the answers, correct gently,
   and append his own words (cleaned up, not rewritten) to `docs/LEARNING_LOG.md` under the phase.
4. When the developer asks "why", answer with the trade-off (quality, cost, speed, latency), not just the rule.
5. Never introduce a library, pattern or config value without one sentence on why it is needed.
6. Ask before adding any dependency not named in this file or the plan.

## Working style
- Present a plan first and wait for approval before editing files.
- Keep `DESIGN.md` true: when a decision changes, update it (and this file) in the same commit.
- At the end of each phase remind the developer to run `/export` to `docs/ai-logs/phase-NN.md`.
