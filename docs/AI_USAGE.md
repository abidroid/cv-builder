# AI usage

How AI tools were used to build this project. The code was written by Claude Code under my direction. I approved
every plan, checked the results, made the decisions listed below, and must be able to explain every part.

## Tools and models

| Tool | Model | Used for |
| --- | --- | --- |
| Claude Code | Claude Opus 5.5 (phase 0), Claude Opus 5.6 (phases 1 to 10) | Planning, code, tests, documents, phase by phase |

The models **inside** the product and the evaluation are a different matter: Claude Sonnet 5.5, Claude Haiku 5.5
and OpenAI `gpt-6.1-terra`. See [DESIGN.md](../DESIGN.md), section 3.

## Configuration

| Setting | What it does |
| --- | --- |
| [`CLAUDE.md`](../CLAUDE.md) | Read at the start of every session: the golden rule, design decisions, layers, Git rules, teaching mode |
| [`DEVELOPMENT_PLAN.md`](DEVELOPMENT_PLAN.md) | The phases, each with tasks, "done when" checks and questions to me |
| Plan mode | Claude may only read until I approve the plan |
| Teaching mode (in `CLAUDE.md`) | A concept briefing before each phase, three questions to me after it |
| Claude Code memory | Four working rules of mine and the addresses of the live app: no mention of Claude in commits, keep merged branches, a report after each phase, no screen recording before the end |
| Claude in Chrome | Used to try the website and to take the pictures in `docs/evidence/` |

## How I worked

- One phase at a time: concept briefing and plan first, my approval before any file changed.
- After each phase I answered questions about it in [LEARNING_LOG.md](LEARNING_LOG.md). Answers that the
  assistant prepared for me are marked there.
- No keys, `.env` values or real CVs were pasted into a session.

**Decisions and work that were mine:** the approval of each plan, the answer key of the golden set, the blind
grades of 12 CVs, the verdict on every line the judge flagged, a lower evaluation budget, and a separate database
for the live app.

## Prompts and chat history

- **[PROMPTS.md](PROMPTS.md): every message I typed**, in order.
- The sessions, exported from Claude Code. An export starts at the last `/compact`, so some logs begin in the
  middle of a phase; `PROMPTS.md` has no such gap.

| Phase | Log |
| --- | --- |
| 0 — Scaffold and skeleton deploy | [scafolding-phase-00.md](ai-logs/scafolding-phase-00.md) |
| 1 — Schemas, LLM helper and parsing | [phase-01.md](ai-logs/phase-01.md) |
| 2 — The Analyst agent | [analyst-agent-phase-02.md](ai-logs/analyst-agent-phase-02.md) |
| 3 — Interviewer and the graph | [interviewer-agent-phase-03.md](ai-logs/interviewer-agent-phase-03.md) |
| 4 — Writer, Fact-Checker, ATS and rendering | [writer-factcheck-phase-04.md](ai-logs/writer-factcheck-phase-04.md) |
| 5 — API, auth, guardrails and monitoring | [phase-05.md](ai-logs/phase-05.md) |
| 6 — Frontend | [phase-06.md](ai-logs/phase-06.md) |
| 7 — Evaluation | [phase-07.md](ai-logs/phase-07.md) |
| 8 — Monitoring and bonuses | [phase-08.md](ai-logs/phase-08.md) |
| 9 — Edge cases and evidence | [phase-09.md](ai-logs/phase-09.md) |
| 10 — Submission | [phase-10.md](ai-logs/phase-10.md) |

## Prompts inside the product

Each prompt is a file with a version, which is logged with every call. A released version is never edited.

| Agent | Files in `app/agents/prompts/` (in use) |
| --- | --- |
| Analyst | `analyst_job.v1` job ad · `analyst_cv.v1` CV · `analyst_gap.v1` gap analysis · `vision_transcribe.v1` scanned pages |
| Interviewer | `interviewer_questions.v2` · `interviewer_answer.v2` |
| Writer | `writer_cv.v2` · `writer_rewrite.v1` · `writer_letter.v1` · `writer_letter_rewrite.v1` |
| Fact-Checker | `fact_checker.v2` |
| Guardrail | `guardrail_chat.v1` |
| Evaluation (`evals/prompts/`) | `simulated_candidate.v1` · `single_agent.v1` · `judge_claims.v1` · `judge_quality.v1` · `judge_interview.v1` · `judge_letter.v1` |
