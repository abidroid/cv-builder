# Requirements — AI CV Builder & Optimizer

Portfolio 02 · IEC Cohort 35 · Instructor: Osama Izhar · Due **Tue 5 Jan 2027**

What the system must do, mapped to the grading rubric IDs (M = mandatory, B = bonus).
The brief and rubric are in `docs/brief/`. Tech stack and rules live in `CLAUDE.md`.

## Scope

The system turns a person’s real experience into an ATS-friendly CV tailored to a job description, and never invents a fact. It has two entry paths that join one shared pipeline.

- **Path A — build from scratch:** no CV yet. An interviewer agent asks questions in a chat, pauses for each answer, and builds a structured profile from what the user says.
- **Path B — optimise an existing CV:** the user uploads a CV (PDF or DOCX) and a job description. The system finds gaps, rewrites to fit the job, and shows a change log and an ATS score before and after.
- **Shared pipeline:** Analyze → Gather → Write → Verify → Export. A router picks Path A or B; a Writer drafts; an independent Fact-Checker rejects any claim not backed by the profile, sending the draft back to the Writer up to a fixed retry limit.
- **Output:** the CV as PDF and DOCX, plus an ATS report, a change log (Path B) and a profile review screen.
- **Golden rule:** the user’s own words and documents are the only source of facts. Missing information becomes a question to the user, never a guess.

## Functional requirements

Twenty requirements cover the mandatory rubric; bonus items B1–B7 are listed separately so they never delay the core.

| ID | Requirement | Rubric |
| --- | --- | --- |
| FR-01 | The user picks Path A (build) or Path B (optimise) and pastes a job description (JD). | M8 |
| FR-02 | The Analyst agent's job step extracts role, seniority, must-have and nice-to-have skills, and keywords into a Pydantic schema before anything else runs. | M2, M4 |
| FR-03 | A router sends the session to Path A or Path B based on whether a CV was uploaded. | M2 |
| FR-04 | Path A: an Interviewer agent asks job-specific questions in a sensible order, follows up on vague answers, and accepts “I don’t know” or “skip”. | M4 |
| FR-05 | The interview pauses after each question and resumes from saved state, even after a page reload; it stops on its own at a set maximum number of questions. | M2, M4 |
| FR-06 | Path B: PDF and DOCX CVs are parsed into the same structured profile used by Path A. | M5 |
| FR-07 | Path B: a gap analysis lists matched, missing and transferable skills, then asks the user only about real gaps. | M5 |
| FR-08 | The user reviews and edits the structured profile before any CV is written. | M4, M8 |
| FR-09 | A Writer agent drafts the CV only from profile facts; every bullet keeps a link to its source fact. | M6 |
| FR-10 | An independent Fact-Checker agent checks every claim against the profile, rejects unsupported ones, and returns the draft to the Writer, up to a fixed retry limit. | M2, M6 |
| FR-11 | Numbers, dates, titles and employers appear only if the user gave them; the candidate’s fit is never overstated. | M6 |
| FR-12 | Path B shows a change log (what changed and why) and an ATS keyword score before and after. | M5 |
| FR-13 | The CV exports as PDF and editable DOCX from the same content: single column, standard headings, selectable text, normally 1–2 pages. | M7 |
| FR-14 | The frontend shows the interview chat, profile review, CV preview, downloads, an Agent Activity panel, the ATS report and the change log. | M8 |
| FR-15 | A session-based REST API: start, answer, state, generate, download, delete — documented in Swagger with examples. | M12 |
| FR-16 | An evaluation suite of at least 15 golden cases (8+ Path B, 7+ Path A), including a career switcher, junior applying for senior, weak match and CV with gaps. | M9 |
| FR-17 | A simulated-candidate agent answers Path A interviews during evaluation. | M9 |
| FR-18 | Six metrics: fabrication rate (target 0%), fact preservation, keyword coverage, interview efficiency, CV quality (LLM judge checked against 10+ of my own labels), cost and latency. | M9, M10 |
| FR-19 | A single-agent baseline and one other variant are compared on the same golden set; the whole eval runs with one command. | M10 |
| FR-20 | Notebooks test each agent, then the full graph; pytest covers routing, loop limits, a planted fabrication being rejected, rendering, and user A being unable to read user B’s session. | M13 |

**Bonus:** all seven bonus items are in scope. Each is built only after the mandatory flow works end to end, because bonus marks count only if the core is understood.

| ID | Bonus requirement | Marks |
| --- | --- | --- |
| B1 | Signup and login; hashed passwords; JWT on every session and CV endpoint; each user sees only their own CVs. | 4 |
| B2 | The Writer agent, in cover-letter mode, writes a letter for the same job from the verified profile; it passes the Fact-Checker and is included in the evaluation. | 4 |
| B3 | Next.js + TypeScript + Tailwind + shadcn/ui frontend, fully wired to the API. | 3 |
| B4 | Side-by-side diff of the original and optimised CV (Path B), and at least two ATS-friendly templates to choose from. | 3 |
| B5 | JD as PDF, DOCX or a job-posting URL; CV as TXT, MD or a LinkedIn profile PDF export (3+ extra sources). | 2 |
| B6 | At least 8 of the brief’s edge cases handled and proven in docs/evidence/: scanned CV, two-column or table CV, JD with no clear requirements or very long JD, candidate missing most must-haves, refused or one-word answers, CV vs interview contradictions, 6-page CV condensed to 2, fresh graduate, LLM timeout mid-interview (session resumes), several users’ sessions at once. | 4 |
| B7 | Demo video covering all 14 checklist items in the brief. | 4 |

## Non-functional requirements

| ID | Area | Requirement | Rubric |
| --- | --- | --- | --- |
| NFR-01 | Truthfulness | Zero fabrications in submitted samples; any slip found is reported in EVAL.md, never hidden. | M6 |
| NFR-02 | Guardrails | Reject empty or overly long input, text that is not a JD, and off-topic chat with clear messages. | M11 |
| NFR-03 | Prompt injection | Treat CV and JD text as data; detect and neutralise hidden instructions inside uploaded documents. | M11 |
| NFR-04 | Privacy | Never log CV contents or personal details; traces store IDs and metrics only; DELETE removes a session and its files. | M11 |
| NFR-05 | Uploads | PDF and DOCX only, size-capped; scanned or unreadable files get a clear error. | M5, M11 |
| NFR-06 | Errors | Correct status codes: 200, 201, 204, 400, 401, 404, 409, 413, 415, 422, 429, 503, each with a consistent JSON error body. | M12 |
| NFR-07 | Reliability | Timeouts and retries on every LLM call; loop limits on the interview and the Writer ↔ Fact-Checker cycle. | M2, M14 |
| NFR-08 | Monitoring | Every session traced through each agent; p50/p95 latency, tokens, cost per CV and error rate per agent and per path on a dashboard. | M18 |
| NFR-09 | Deployment | Backend and frontend live at a public URL; both paths and both downloads work there. | M17 |
| NFR-10 | Code quality | Layered modules, one per agent; prompts in versioned files; type hints and docstrings; settings in config, secrets in env vars. | M1, M14 |
| NFR-11 | Version control | Public repo, feature branches merged into main, meaningful commits; no real CVs or keys committed. | M15 |
| NFR-12 | Documentation | README (URL, setup, agent diagram, run/test/eval), DESIGN.md, EVAL.md, AI-usage notes, samples/ with 3+ CVs per path, docs/evidence/. | M3, M16 |
| NFR-13 | Understanding | I can explain every line and design choice; anything I cannot explain is removed, since it would score zero. | All |

## Out of scope

- Third-party resume-builder or ATS APIs (banned by the brief).
- Handwritten CVs and images other than scanned PDF pages; scanned PDFs are read with Claude vision (B6).
- Applying to jobs, job search or LinkedIn automation.
- Storing real CVs in the repo; samples use invented test personas.
