# AI CV Builder & Optimizer — Development Plan

Portfolio 2 · Multi-Agent System · Muhammad Abid · Deadline **Tue 5 Jan 2027**

This file is for you; `CLAUDE.md` is for Claude Code. Feed Claude Code one phase at a time using the
prompt in each phase. Every phase ends with you explaining the new code back, so you can defend every
line. The design and its reasons are in `DESIGN.md`; the requirements are in `docs/REQUIREMENTS.md`.

## 1. Goal and scoring strategy

Build every mandatory item first, then all seven bonuses. Bonus marks (24) can recover lost mandatory
marks up to the 100 cap, but count only if you understand the core. **Two pass gates: M2 (agent
design) and M9 (measured evaluation) — a working demo without measured results will not pass.** So
the golden set is drafted on day 3 and evaluation is a full phase, not an afterthought.

| ID | Criterion | Marks | What earns full marks | Phase |
| --- | --- | --- | --- | --- |
| M2 | Agent design & orchestration (GATE) | 12 | ≥2 agents incl. independent Fact-Checker (we use 4: Analyst, Interviewer, Writer, Fact-Checker); every choice justified; rejected designs; single-agent comparison with numbers; state kept between interview turns | 2–4, 7 |
| M6 | No fabrication & Fact-Checker | 12 | Every claim traceable; numbers only if given; planted fabrications caught; no fabrication in samples (or reported in EVAL.md) | 4, 7 |
| M9 | Golden set, simulated candidate & metrics (GATE) | 10 | ≥15 cases (8+ B, 7+ A) incl. hard cases; simulated candidate; all six metrics with real numbers | 7 |
| M4 | Path A — build from scratch | 7 | JD analysed first; job-specific questions in order; follow-ups on vague answers; "I don't have it" handled; stops on its own; profile review | 3, 6 |
| M5 | Path B — optimise | 7 | PDF + DOCX parsed; gap analysis (matched/missing/transferable); questions only on plausible gaps; facts unchanged; change log; ATS before/after | 2, 4, 6 |
| M10 | Judge check, baseline & reproducibility | 6 | Tools justified; judge checked vs ≥10 own labels; single-agent baseline + one more config; one command; honest failure analysis | 7 |
| M7 | PDF & DOCX, ATS-friendly | 5 | Both formats from same content; single column, standard headings, selectable text, 1–2 pages | 4 |
| M8 | Frontend | 5 | Path choice, inputs, interview chat, profile review, preview, downloads, Agent Activity panel, ATS report, change log | 6 |
| M11 | Guardrails & privacy | 5 | Empty/long input, not-a-JD, off-topic, injection in chat AND inside CV/JD, protected attributes, no leaks; each proven | 5, 9 |
| M3 | DESIGN.md justification | 4 | Every decision: choice, why, alternatives, trade-offs, backed by eval numbers | all, 10 |
| M12 | API design, errors & docs | 4 | Session API explained; correct codes + one error shape; Swagger examples | 5 |
| M13 | Testing (notebooks, then API) | 4 | Notebooks per agent + full graph; API tests both paths; routing, loop limits, Fact-Checker, rendering; executed | 1–5 |
| M17 | Deployment | 4 | Backend + frontend at a public URL, both paths working | 0, 5, 6 |
| M18 | Monitoring | 4 | Per-agent tracing; p50/p95, tokens, cost per CV, error rate per agent/path on a dashboard | 5, 8 |
| M1 | Project structure | 3 | Layered; one module per agent; versioned prompt files; routes only call services | 0 |
| M14 | Code quality | 3 | Docstrings, types, config module, secrets in env, timeouts + retries | all |
| M16 | README, samples, screenshots, AI docs | 3 | README with URL, setup, agent diagram, how to run service/tests/eval; samples/; evidence/; AI usage | 10 |
| M15 | Git & GitHub | 2 | Feature branches, many meaningful commits, nothing sensitive | all |
| B1 | JWT auth | 4 | Hashed passwords, JWT on session/CV routes, per-user isolation | 5 |
| B2 | Cover letter agent | 4 | Tailored, passes Fact-Checker, included in evaluation | 8 |
| B6 | Edge cases | 4 | ≥8 brief edge cases handled and proven | 9 |
| B7 | Demo video | 4 | All 14 checklist items, explained | 10 |
| B3 | Modern frontend | 3 | Next.js + Tailwind + shadcn/ui, well integrated | 6 |
| B4 | Visual diff & templates | 3 | Side-by-side diff (Path B) + 2 ATS-friendly templates | 8 |
| B5 | More input sources | 2 | 3+ of: JD as PDF/DOCX/URL, CV as TXT/MD/LinkedIn PDF | 8 |

Rubric traps: (1) anything you cannot explain scores 0; (2) a fabrication the instructor finds that
EVAL.md does not report = Missing under M6, while a reported one = Good; (3) a real CV or a key in Git
costs M15 — `.env` and `uploads/` go in `.gitignore` before the first commit; (4) without a video,
`docs/evidence/` must prove every guardrail, edge case and the monitoring dashboard.

## 2. Before day 1 (you, not Claude Code)

- [ ] Anthropic API key (Sonnet 5.5 + Haiku 5.5), OpenAI API key (judge only).
- [ ] Neon: new project `cv-builder`, branches `production` (live), `dev` (local) and `test` (pytest); copy the DIRECT connection strings.
- [ ] Langfuse Cloud: new project `cv-builder`; public + secret keys.
- [ ] Render account connected to GitHub.
- [ ] Empty public GitHub repo `cv-builder`; clone to `D:\development\iec35\cv-builder`.
- [ ] Unzip this kit into the repo; copy `.env.example` to `.env` and fill it locally. Never paste keys into any chat.
- [ ] Put the brief PDF and rubric xlsx in `docs/brief/`.

## 3. How to run each phase (the learning loop)

1. `git switch main; git pull; git switch -c <branch>`.
2. Start `claude`, switch to plan mode (Shift+Tab), paste the phase prompt.
3. Read Claude's concept briefing and plan. Ask about anything unclear **before** approving.
4. Let it build. Watch the files it creates; ask "why" whenever something is new.
5. Run the "Done when" checks yourself.
6. Answer the **Explain it back** questions in your own words. Claude corrects you and saves your
   answers to `docs/LEARNING_LOG.md`. These become your video notes.
7. `/export docs/ai-logs/phase-NN.md`, then ruff + pytest, push, `gh pr create --fill`, merge, check the Render deploy.

Standard prompt (replace N):
> Read CLAUDE.md, DESIGN.md, docs/REQUIREMENTS.md and Phase N in docs/DEVELOPMENT_PLAN.md. Do Phase N
> only. Start with the concept briefing and your plan, then wait for my approval.

## 4. Architecture in one picture

```text
START   Next.js -> POST /sessions -> guardrails (size, type, injection scan) -> parse JD (+CV)
        -> graph: router --A--> Analyst (job step) --------------------------------\
                         --B--> Analyst (job ∥ CV steps) -> Analyst (gap step) --> Interviewer
INTERVIEW Interviewer asks -> interrupt() -> checkpoint (Neon) -> POST /answers -> resume ... (max 12)
REVIEW  GET state -> user edits profile -> PUT /profile
GENERATE POST /generate (202) -> Writer -> Fact-Checker (rules + LLM) -> rewrite? (max 2)
        -> ATS scorer + change log -> cv_json saved ; frontend polls GET /sessions/{id}
DOWNLOAD GET /cv.pdf | /cv.docx -> rendered on demand (ReportLab / python-docx)
        every agent call: ActivityEvent row + Langfuse span (masked)
```

## 5. Schedule

| Phase | Dates | Branch | Focus |
| --- | --- | --- | --- |
| 0 | Mon 21 Dec | `chore/00-scaffold` | Scaffold, config, DB, health, CI, skeleton deployed on Render |
| 1 | Tue 22 Dec | `feat/01-schemas-parsing` | Pydantic schemas, LLM helper, file parsing (+ vision) |
| 2 | Wed 23 Dec | `feat/02-analyst-agent` | Analyst agent (job, CV and gap steps); golden-set draft |
| 3 | Thu 24 – Fri 25 Dec | `feat/03-interview-graph` | Interviewer, graph, router, interrupt/resume, checkpointer |
| 4 | Sat 26 – Sun 27 Dec | `feat/04-writer-checker-render` | Writer, Fact-Checker, ATS, change log, PDF/DOCX |
| 5 | Mon 28 Dec | `feat/05-api-auth-guardrails` | Auth, session API, guardrails, errors, rate limits, Langfuse · **submit Assignment 11** |
| 6 | Tue 29 – Wed 30 Dec | `feat/06-frontend` | Next.js app, all screens, Agent Activity panel |
| 7 | Thu 31 Dec – Fri 1 Jan | `feat/07-evaluation` | Golden set, simulated candidate, judge, 3 configs, EVAL.md |
| 8 | Sat 2 Jan | `feat/08-bonus-monitoring` | Dashboard, Writer cover-letter task (B2), diff + templates (B4), input sources (B5) |
| 9 | Sun 3 Jan | `feat/09-edge-cases` | B6 edge cases, guardrail evidence |
| 10 | Mon 4 Jan | `docs/10-submission` | README, DESIGN, EVAL, samples, AI usage, video · **submit Assignment 12** |
| — | Tue 5 Jan | — | Buffer, final check at the public URL, submit Portfolio 2 |

If a phase slips, cut from Phase 8–9 bonus scope first, never from Phases 4, 5 and 7.

---

## Phase 0 — Scaffold and skeleton deploy (Mon 21 Dec)

**Goal:** an empty but correctly layered app, deployed on Render on day 1.

Tasks
- `uv init`; `pyproject.toml` with ruff + pytest config; `.gitignore` (.env, .venv, uploads/, node_modules/, frontend/out/, __pycache__).
- Folder structure from CLAUDE.md with module docstrings.
- `config.py` (all settings from `.env.example`), `db.py` (async psycopg engine, Neon), `exceptions.py`,
  `observability.py` (logging + request-id middleware), error handlers with the one error shape.
- `GET /health` (checks DB). Alembic initialised; first migration for `users`.
- `render.yaml` checked; Render Blueprint deployed; `/health` green at the public URL.
- GitHub Actions: ruff + pytest on push.
- `docs/LEARNING_LOG.md`, `docs/AI_USAGE.md` stubs.

Done when
- [ ] `uv run pytest` passes (health test, error-shape test).
- [ ] `https://<api>.onrender.com/health` returns 200; Render logs show one uvicorn worker.
- [ ] No secret in Git (`git log -p | Select-String "sk-"` finds nothing).

Explain it back
1. Why do routes never contain business logic, and where does it go instead?
2. What does the request-id middleware give you when something fails in production?
3. Why deploy a skeleton on day 1 instead of at the end?

## Phase 1 — Schemas, LLM helper and parsing (Tue 22 Dec)

**Goal:** every data shape exists as a Pydantic model; any CV file becomes clean text.

Tasks
- `app/schemas/`: Fact (id, type, value, source, source_ref, quote), CandidateProfile, JobProfile,
  Slot, Question, GapReport, FitAssessment, Claim (text, fact_ids), CVDraft, Verdict, FactCheckReport,
  CVDocument, CVState; with `json_schema_extra` examples.
- `app/llm.py`: model factory from config, `structured(model, schema, prompt, inputs)` with one
  validation retry, token/latency capture, `FakeLLM` for tests.
- Prompt loader for `app/agents/prompts/<agent>.vN.md`.
- `app/parsing/`: validate (magic bytes, size, type), pdf (PyMuPDF blocks, column-aware order),
  docx (paragraphs + tables), text (TXT/MD), vision (scanned page -> PNG -> Haiku, one page at a time),
  jd_source (text | file | URL).
- 6 synthetic CVs in `evals/cases/path_b/files/`: plain PDF, two-column PDF, table DOCX, scanned PDF,
  long 6-page PDF, LinkedIn-export-style PDF. Invented personas only.
- `notebooks/01_parsing.ipynb` runs all six.

Done when
- [ ] All six sample CVs extract readable text in the notebook (scanned one via vision).
- [ ] Unit tests: wrong type -> 415, > 5 MB -> 413, no text and vision fails -> 400.
- [ ] `FakeLLM` returns a valid `JobProfile` in a test.

Explain it back
1. Why does every agent return a Pydantic object instead of text?
2. How does the parser keep a two-column CV in reading order?
3. Why are scanned pages sent to Claude vision one at a time?

## Phase 2 — The Analyst agent (Wed 23 Dec)

**Goal:** a JD becomes a JobProfile; a CV becomes a CandidateProfile with sourced facts; Path B gets a gap analysis.

Tasks
- `agents/analyst.py` with three steps, each with its own prompt file, schema and tests:
  - `analyse_job` (prompt `analyst_job.v1.md`, incl. `is_job_description`);
  - `parse_cv` (prompt `analyst_cv.v1.md`): every fact tagged with its CV section and exact quote;
  - `analyse_gaps` (prompt `analyst_gap.v1.md`): matched / missing / transferable, plausible gaps, FitAssessment.
- Draft the golden set: 8 Path A cases (JD + hidden fact sheet) and 8 Path B cases (CV + JD), incl.
  career switcher, junior → senior, weak match, CV with gaps/unclear dates.
- Notebook `02_analyst`: all three steps on 3 cases each.

Done when
- [ ] A non-JD text (a recipe) gets `is_job_description=false`.
- [ ] Every CandidateProfile fact has a source and a quote found verbatim in the CV text (unit-tested).
- [ ] The weak-match case gets `fit = weak`.

Explain it back
1. Why are the Analyst's steps on Haiku but the Writer on Sonnet?
2. Why is the Analyst one agent with three steps instead of three agents?
3. Why does each fact store the exact quote it came from? What makes a gap "plausible"?

## Phase 3 — Interviewer and the graph (Thu 24 – Fri 25 Dec)

**Goal:** both paths run through one graph; the interview pauses and resumes across restarts.

Tasks
- `agents/interviewer.py` + prompt v1: slot planning, ordering, follow-ups (max 2/slot),
  "I don't have it" -> declined + one transferable-experience question, records facts with source.
- `graph.py`: `CVState`, router node (code), Path A / Path B branches, parallel Analyst job ∥ CV steps,
  interview node with `interrupt()`, stop rules (slots done, 12 questions, 3 off-topic), review stop.
- Checkpointer: `AsyncPostgresSaver` on Neon; `setup()` at startup; thread_id = session id.
- ActivityEvent written per node (no CV text).
- Notebook `03_interviewer` with InMemorySaver; then a script that resumes after restarting Python (Postgres).
- Tests: routing A vs B; interview stops at 12; vague answer triggers a follow-up; "skip" fills nothing.

Done when
- [ ] Kill the Python process mid-interview, restart, resume the same thread: next question continues correctly.
- [ ] Tests for routing and loop limits pass.

Explain it back
1. What exactly does `interrupt()` do, and why does it need a checkpointer and a thread_id?
2. A resumed node runs again from its start — what must you avoid doing before the interrupt?
3. Why is the router plain code and not an LLM?

## Phase 4 — Writer, Fact-Checker, ATS and rendering (Sat 26 – Sun 27 Dec)

**Goal:** a confirmed profile becomes a verified CV, scored, as PDF and DOCX.

Tasks
- `agents/writer.py` `write_cv` + prompt `writer_cv.v1.md`: summary, bullets, skills, section order; every claim cites fact_ids;
  Path B: reasons per change, employers/titles/dates/degrees untouched.
- `truth.py` (layer 1): fact ids exist; numbers appear in cited facts; names/titles/dates/degrees exact;
  no unknown skills/tools; no protected attributes.
- `agents/fact_checker.py` + prompt `fact_checker.v1.md` (layer 2): sees only claims + cited facts; verdict per claim.
- Graph loop: failing claims back to Writer (max 2 rewrites), then drop + log.
- `ats.py` (weights from DESIGN.md), `changelog.py`.
- `rendering/`: CVDocument builder, ReportLab PDF (classic template), python-docx DOCX.
- Notebooks `04_writer_checker`, `05_rendering_ats`, `06_full_graph` (both paths end to end).
- Tests: planted fabrications (fake employer, invented 30%, "Senior" added to a title) each rejected;
  rewrite loop stops at 2; PDF + DOCX open, contain the same sections and text; ATS deterministic.

Done when
- [ ] Full graph produces a PDF and DOCX for one Path A and one Path B case.
- [ ] Fabrication tests pass; the dropped-claim path is logged in ActivityEvent.
- [ ] PDF text is selectable (copy-paste test) and fits 1–2 pages.

Explain it back
1. Walk through the two checking layers with one fabricated claim.
2. Why is the ATS score code and not an LLM?
3. How do you guarantee the PDF and DOCX contain the same content?

## Phase 5 — API, auth, guardrails and monitoring (Mon 28 Dec) · submit Assignment 11

**Goal:** the whole flow works over HTTP, securely, at the public URL.

Tasks
- Auth (signup, login, me, delete me): pwdlib argon2, PyJWT; `users` table.
- `services/session_service.py` + `routes/sessions.py`: all routes in CLAUDE.md with Swagger examples,
  `responses=`, correct codes; generate runs as a background task (202) and the client polls.
- Guardrails: input limits, document injection scan (remove + log), chat off-topic/jailbreak
  classifier, output checks; slowapi limits.
- Langfuse CallbackHandler with masking; one trace per session, span per agent, tags path/agent/model.
- Session expiry cleanup at startup.
- API tests: both paths end to end with FakeLLM; every error code; user A cannot read B's session (404);
  injection inside a CV is removed and logged; log output contains no sample email/phone.
- Deploy; run one live session at the public URL.

Done when
- [ ] `uv run pytest` green; Swagger shows examples for every route.
- [ ] One real Path A and one Path B session completed at the public URL; traces visible in Langfuse with no CV text.

Explain it back
1. Why return 404, not 403, for another user's session?
2. How does a hidden instruction inside an uploaded CV get neutralised?
3. Why does generate return 202 instead of waiting?

## Phase 6 — Frontend (Tue 29 – Wed 30 Dec)

**Goal:** every screen the brief lists, polished (B3).

Tasks
- Next.js (App Router, `output: "export"`), Tailwind, shadcn/ui, TanStack Query; API base URL from env.
- Screens: login/signup; start (path choice, JD text/file/URL, CV upload); interview chat with
  "Question n of max 12"; gap analysis (Path B); profile review/edit with source per fact; generate +
  progress; results (CV preview, PDF/DOCX download, ATS score + matched/missing keywords, before/after
  for B, change log); Agent Activity panel (agent order, decisions, every Fact-Checker verdict incl. rejected);
  my sessions list with delete.
- Static routes only (`/session?id=...`). Deploy as Render static site; add its URL to `CORS_ORIGINS`.

Done when
- [ ] Both paths completed end to end in the browser at the public URL.
- [ ] Refreshing mid-interview resumes at the same question.

Explain it back
1. Why a static export instead of a Next.js server on Render?
2. How does the frontend know when generation is finished?
3. Where do the Agent Activity entries come from?

## Phase 7 — Evaluation (Thu 31 Dec – Fri 1 Jan)  · PASS GATE

**Goal:** real, reproducible numbers for EVAL.md, and the single-agent comparison for DESIGN.md.

Tasks
- Finalise 16 cases (8 A, 8 B) in `evals/cases/`; synthetic only.
- `simulated_candidate.py`: answers only from the hidden fact sheet; says "I don't have that" otherwise.
- `metrics.py` (pure, unit-tested): fabrication rate, fact preservation, keyword coverage before/after,
  interview efficiency (questions, % fact sheet captured, repeats/irrelevant), cost and latency per path.
- `judge.py`: OpenAI judge rubric (relevance, clarity, impact, professionalism); you label 12 outputs
  in `evals/labels/`; report agreement.
- `baseline.py`: single Sonnet agent, same tools and prompts. Configs: multi_agent, single_agent, no_fact_checker.
- `python -m evals.run --config all` writes `evals/results/<date>/` (JSON + Markdown) and Langfuse datasets.
- EVAL.md: method, tool choices and why, results tables, winner, failure analysis, every fabrication found.
- Copy the comparison numbers into DESIGN.md (replace TODO(eval)).

Done when
- [ ] One command reproduces all results.
- [ ] EVAL.md has all six metrics with real numbers, judge agreement %, and a failure analysis.

Explain it back
1. How is fabrication rate computed, exactly?
2. What did the single-agent baseline do worse (or better), and why?
3. Why must you check the judge against your own labels?

## Phase 8 — Monitoring dashboard and bonuses B2, B4, B5 (Sat 2 Jan)

Tasks
- Langfuse dashboard: p50/p95 latency, tokens, cost per CV, error rate, split by agent and path; screenshot to `docs/evidence/`.
- B2: Writer task `write_cover_letter` + prompt `writer_letter.v1.md`; checked by the same Fact-Checker; added to the evaluation. (Rubric B2 asks for "an agent" that writes the letter: the Writer agent does.)
- B4: second ATS-friendly template (modern); side-by-side diff view in the frontend (Path B).
- B5: JD as PDF/DOCX/URL; CV as TXT/MD/LinkedIn PDF; tests for each.

Done when
- [ ] Dashboard screenshot committed; cover letter passes the Fact-Checker on 3 cases; diff + 2 templates visible.

Explain it back
1. Where does "cost per CV" come from?
2. How is the cover letter held to the no-invention rule?
3. What makes the second template still ATS-friendly?

## Phase 9 — Edge cases and evidence (Sun 3 Jan)

Tasks: handle and prove ≥ 8 brief edge cases with a test or screenshot each in `docs/evidence/`:
scanned CV; two-column/table CV; JD with no clear requirements; very long JD; candidate missing most
must-haves (honest weak-match message); one-word / refused answers; CV vs interview contradiction
(ask which is right); 6-page CV condensed to 2; fresh graduate; LLM timeout mid-interview (session
resumes); several users at once. Also screenshot every guardrail (injection in CV, jailbreak in chat,
not-a-JD, oversized file, wrong type, generate before interview done → 409).

Done when
- [ ] `docs/evidence/README.md` lists each edge case and guardrail with its proof file.

## Phase 10 — Submission (Mon 4 Jan) · submit Assignment 12

Tasks
- README: public URLs, what it does, setup, configuration, agent diagram (Mermaid from DESIGN.md),
  how to run the service, tests and evaluation, screenshots.
- DESIGN.md final (every TODO replaced with numbers); EVAL.md final.
- `samples/`: 3+ generated CVs per path with their inputs (synthetic personas).
- `docs/AI_USAGE.md`: tools used, how, complete prompts / exported sessions (`docs/ai-logs/`).
- Demo video (B7), covering the brief's checklist: intro and two paths; architecture and agent
  diagram; design decisions (why four agents, roles, orchestration, LLM per agent, interview, fact-checking);
  Path A end to end (≥4 questions incl. a follow-up, review, PDF + DOCX); Path B end to end (gap
  analysis, questions, CV, change log, ATS before/after); Fact-Checker rejecting a claim in Agent
  Activity; weak match; every guardrail incl. injection in a CV/JD and a chat jailbreak; two error
  cases with status codes; edge cases; evaluation run + results + single vs multi-agent + failure
  analysis; tests running; Swagger; both paths at the public URL; monitoring dashboard; each bonus.

Done when
- [ ] A fresh clone + `.env` + README steps runs locally; the public URL works for both paths.
- [ ] Nothing sensitive in the repo; all branches merged.

## Tue 5 Jan — buffer and submit
Re-run the evaluation once, check the deployed app from a phone, submit the repo URL.
