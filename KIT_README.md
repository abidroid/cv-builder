# Starter kit — how to use (delete this file after setup)

1. Create the empty public repo `cv-builder` on GitHub and clone it to `D:\development\iec35\cv-builder`.
2. Unzip this kit into that folder (CLAUDE.md must be at the repo root).
3. `copy .env.example .env` and fill it in. Never commit `.env`.
4. First commit on main: `git add . ; git commit -m "chore: starter kit (CLAUDE.md, plan, design, requirements)"`.
5. Open `docs/DEVELOPMENT_PLAN.md`, do the "Before day 1" checklist, then start Phase 0 in Claude Code.

| File | For |
| --- | --- |
| CLAUDE.md | Claude Code: rules, stack, structure, API contract (read every session) |
| docs/DEVELOPMENT_PLAN.md | You: phases, prompts, done-when checks, explain-it-back questions |
| DESIGN.md | Graded design doc (M3); starter from Assignment 12, keep it updated |
| docs/REQUIREMENTS.md | FR/NFR mapped to rubric IDs |
| docs/brief/ | Instructor brief + rubric |
| render.yaml | Render Blueprint (API on 0.5c-512mb + static frontend) |
| .env.example, frontend/.env.example | Every config variable, no values |
| .gitignore | Keeps .env, uploads and real CVs out of Git |
