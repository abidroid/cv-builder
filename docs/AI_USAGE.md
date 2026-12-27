# AI usage

How AI tools were used to build this project.

## Tools

| Tool | Used for |
| --- | --- |
| Claude Code (Claude Opus 5.5 in phase 0, Claude Opus 5.6 in phases 1 to 8) | Planning and writing code phase by phase, following `CLAUDE.md` and `docs/DEVELOPMENT_PLAN.md` |

## How I worked

- One phase at a time, in plan mode: concept briefing and plan first, my approval before any file changed.
- I asked "why" for every new library, pattern and config value, and explained each phase back in
  my own words (`docs/LEARNING_LOG.md`). Answers I asked for instead are marked there.
- No keys, `.env` values or real CVs were ever pasted into a session.

## Session logs

Complete exported sessions, one per phase, in `docs/ai-logs/`:

| Phase | Log |
| --- | --- |
| 0 — Scaffold and skeleton deploy | `docs/ai-logs/scafolding-phase-00.md` |
| 1 — Schemas, LLM helper and parsing | `docs/ai-logs/phase-01.md` |
| 2 — The Analyst agent | `docs/ai-logs/analyst-agent-phase-02.md` |
| 3 — Interviewer and the graph | `docs/ai-logs/interviewer-agent-phase-03.md` |
| 4 — Writer, Fact-Checker, ATS and rendering | `docs/ai-logs/writer-factcheck-phase-04.md` |
| 5 — API, auth, guardrails and monitoring | `docs/ai-logs/phase-05.md` |
| 6 — Frontend | `docs/ai-logs/phase-06.md` |
| 7 — Evaluation | `docs/ai-logs/phase-07.md` |
| 8 — Monitoring and bonuses | `docs/ai-logs/phase-08.md` |
