# DESIGN.md — AI CV Builder & Optimizer

> Every decision says what was chosen, why, what was rejected, and the trade-off in quality, cost or
> speed. Evaluation numbers come from `EVAL.md`. Started from the Assignment 12 plan (December 2026) and
> changed together with the code.

## 1. Overview

The system writes a CV from scratch (Path A, interview) or tailors an existing CV (Path B, gap
analysis), for one job description, without inventing a fact. A LangGraph `StateGraph` routes each
session by its input, runs path-specific analysis, then sends both paths through one interview and
one Writer ↔ Fact-Checker loop. Each agent is a node; the shared `CVState` is checkpointed to Neon
after every step (thread_id = session id).

## 2. Agent diagram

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

Stop conditions: the interview stops when no slot is open (each is filled or declined), after 12
questions, or after 3 off-topic turns in a row. The Writer ↔ Fact-Checker loop stops when all claims
are supported or after 2 rewrites (3 drafts); claims still failing are dropped and logged. The cover letter has its own loop with the same limits.

## 3. Agents

The system uses **four agents, one per stage of the brief’s pipeline**: Analyse, Gather, Write, Verify. Routing, ATS scoring, the change-log diff and rendering are plain code, not agents, because they must be repeatable and explainable, not creative.

| Agent | Responsibility | Model | Input → output | Why it is an agent | Stops when |
| --- | --- | --- | --- | --- | --- |
| Analyst | Three internal steps: (1) job analysis, incl. checking the text is a real JD; (2) CV parsing in Path B, every fact tagged with its CV section, scanned pages read through Claude vision; (3) gap analysis in Path B: matched, missing and transferable requirements, plausible gaps, fit | Claude Haiku 5.5 | JD text → `JobProfile`; CV text or page images → `CandidateProfile`; both → `GapReport` + `FitAssessment` | Free-form job ads and CVs need language understanding; “transferable” and “plausible” are judgement calls, not string matches | Each step returns one structured output |
| Interviewer | Plans and asks questions, follows up on vague answers, records each answer as facts with its source | Claude Sonnet 5.5 | `JobProfile`, `CandidateProfile`, `GapReport` (Path B) → next `Question` or `InterviewDone`; new `Fact` items | Must adapt each next question to the last answer, across paused turns | No slot open, 12 questions asked, or 3 off-topic turns in a row |
| Writer | CV summary, experience bullets, skills and section order from profile facts only, with a reason for each change (Path B); bonus task: a cover letter for the same job | Claude Sonnet 5.5 | Confirmed `CandidateProfile` + `JobProfile` → `CVDraft` or `LetterDraft`, every claim listing the `fact_ids` it rests on | Tailoring wording to a job is the core language task | Draft returned, or rewrite requested by the Fact-Checker |
| Fact-Checker | Checks every claim against the cited facts, independently of the Writer | Claude Sonnet 5.5 + deterministic checks | Draft + `CandidateProfile` → `FactCheckReport` (verdict per claim: supported, unsupported or overstated, with reason) | Whether a reworded sentence still says only what the fact says is a meaning question | All claims pass, or the retry limit is reached |

Two more LLM roles exist only in evaluation and are not part of the product: a **Simulated Candidate** (Haiku) that answers Path A interviews from a hidden fact sheet, and a **Judge** (an OpenAI GPT model) that scores CV quality.

**Why four and not fewer:** the brief requires an independent Fact-Checker, so the Writer cannot check itself. Merging the Interviewer into the Analyst would mix a one-shot extraction with a paused, multi-turn loop that has its own stop rules and needs a stronger model.

**Why not more:** the Analyst’s three steps are the same kind of work — reading documents into schemas on the same small model, with no conversation and no decisions about flow — so splitting them into three agents would create agents in name only. Each step still has its own prompt, schema, tests and trace span, and Path B runs the job and CV steps in parallel. The cover letter is a second task for the Writer, held to the same Fact-Checker, rather than a new agent.

**Single-agent baseline:** one Claude Sonnet 5.5 agent with all the same tools and prompts, measured on the same golden set. Result on 16 cases, before and after the fixes that the first run led to (details in `EVAL.md`):

| | Four agents, first → second run | Single agent, first → second run |
| --- | ---: | ---: |
| Fabrication rate | 0.6% → 0.6% (2 of 338 lines) | 0.4% → 0.4% (1 of 231) |
| Original facts kept (Path B) | 100% → 100% | 90.2% → 83.0% |
| Fact sheet captured (Path A) | 87.4% → 91.8% | 78.2% → 69.5% |
| Must-have keywords on the CV | 47.5% → 47.5% | 46.2% → 44.6% |
| Questions per interview (Path A) | 10.75 → 8.38 | 3.62 → 4.12 |
| CV quality (judge, 1 to 5) | 3.78 → 3.80 | 4.00 → 3.89 |
| Cost per CV | $0.097 → $0.088 | $0.079 → $0.079 ($0.198 without prompt caching) |
| Median waiting time | 32 s → 28 s | 20 s → 18 s |

**By the rule fixed before the first run (fabrication, then quality, then cost) the single agent wins both times**, by one line, which is far too small to prove anything. In the second run every flagged line is counted, because I was not sure about three of them. The product keeps the four agents for reasons the rule does not cover: the brief asks for an independent Fact-Checker; the single agent silently lost job titles, dates or degrees in 3 of 8 CVs in each run, and here code copies them; and every step can be tested and traced alone. The price is a slower interview with more questions.

**Hand-offs:** every agent returns a Pydantic object that the graph stores in `CVState`; the next node
reads it from state. No agent parses another agent's free text.

**Orchestration pattern:** router (code) + sequential pipeline + one parallel branch (Path B: JD
job ∥ CV steps of the Analyst) + two bounded loops. Rejected: an LLM supervisor (extra cost and latency, harder
to test, the route is fully decided by the input) and free agent-to-agent chat (hard to bound and
verify).

## 4. Design decisions

| Decision | Choice | Why | Rejected |
| --- | --- | --- | --- |
| Number of agents | 4 agents: Analyst, Interviewer, Writer, Fact-Checker | One agent per pipeline stage (Analyse, Gather, Write, Verify); the Fact-Checker stays independent of the Writer | 1 agent (baseline only); 3 agents (Writer checks itself, or Interviewer merged into Analyst); 6 agents (three single-call extraction agents in name only) |
| Orchestration pattern | Code router + sequential pipeline, a parallel branch (the Analyst’s JD and CV steps in Path B), two bounded loops | Route depends only on the input; order of steps is fixed by the brief | LLM supervisor (extra cost, harder to test), free agent chat (hard to bound) |
| Framework | LangGraph `StateGraph` | Native `interrupt()` + checkpointer, conditional edges, loop counters in state (Assignment 11) | OpenAI Agents SDK, Google ADK, CrewAI, AutoGen, n8n, Flowise, Dify |
| Database access | SQLAlchemy 2.0 async + psycopg 3 + Alembic migrations; `pool_pre_ping` and 5-minute `pool_recycle` | psycopg 3 is also the driver of the LangGraph Postgres checkpointer, so one driver serves both; the pool settings survive Neon suspending idle computes | asyncpg (a second driver just for app tables), raw SQL without migrations |
| State sharing | One typed `CVState` (Pydantic) passed through every node; saved by `PostgresSaver` on Neon | Every agent reads the same validated objects; a session survives restarts | In-memory state, Redis |
| LLM per agent | Sonnet 5.5 for Interviewer, Writer (CV + cover letter) and Fact-Checker; Haiku 5.5 for the Analyst and the simulated candidate; OpenAI GPT model as judge | Quality where writing and checking matter, low cost where the task is extraction; judge from a different family | One model for all (cost or quality loss), a Claude judge (self-preference) |
| Model settings | No temperature; effort `medium` for Sonnet and `low` for Haiku, set in `config.py` | Both models reject a non-default temperature, so runs cannot be made repeatable that way; repeatability comes from schemas, code checks and the evaluation. Effort trades quality for cost and speed: extraction needs little thinking, writing and checking need more. Checked in Phase 7 on 4 cases: Sonnet at `low` was not cheaper ($0.106 against $0.094 per CV) and quality was about the same (4.00 against 4.06), so `medium` stays. Four cases are a hint, not proof; the Haiku level was not varied | Temperature 0 on older models (Sonnet 4.6, Haiku 4.5: higher price per token); API default effort (`high` on Sonnet: slower and dearer) |
| Structured outputs | Pydantic v2 models for every agent output, through the API's JSON-schema mode | Next agent never parses free text; bad output fails validation and is retried once with the error, then 503 | JSON in prompts without validation; a forced tool call (LangChain's default, but Sonnet 5.5 does not support forcing) |
| Text extraction | PyMuPDF for PDF (block order handles two-column layouts), python-docx for DOCX including tables, Claude vision for scanned pages | Local and fast; vision only for the rare scanned CV | Tesseract (system package, weak on columns), resume-parsing APIs (banned) |
| Interview strategy | Slot filling from the `JobProfile` (see Interview strategy) | Questions only about this job; clear stop rule | Fixed questionnaire |
| Quotes in Path B | The model answers with line numbers (at most 5 lines per fact); code copies those lines as the quote and checks that the fact's value stands on them as whole words | A quote cannot be made up, and the answer is much shorter: a six-page CV has over 200 facts | The model types each quote and code compares it (longer output, more retries) |
| Checks beyond the schema | `structured(..., check=...)`: the step's own rules share the single validation retry. After it, an unproven CV fact is dropped and counted in the log; an inconsistent gap report fails with 503 | Pydantic checks the shape, not whether a value is in the CV. A dropped fact can be added at profile review; a requirement missing from the report would go unnoticed | Failing the whole CV for one bad fact; keeping unproven facts |
| Output limit | 24,000 tokens per call | Listing the facts of a six-page CV took 12,000–14,400 tokens and 36–43 s. Only used tokens are paid for. At that speed the 60 s timeout is the real limit: roughly 20,000 tokens, about 8 dense pages | 16,000 (too close); reading long CVs in two halves (faster, but a job split across the halves must be joined again) |
| Fact grouping and draft shape | Each fact has an `entry_id` (`exp1`) tying together one job's employer, title, dates and achievements; the Writer's `CVDraft` holds only that id plus bullets, and code copies employer, title, dates and degree from the facts | The Writer has no field in which to change them; layer 1 still checks the bullet text | The Writer outputs the whole CV (every name and date must then be compared again) |
| Contact details | `ContactInfo`, separate from the facts | The Writer and Fact-Checker do not need a phone number, so prompts leave it out | Contact details as ordinary facts |
| Truthfulness | Fact IDs on every claim + deterministic checks + LLM entailment check (see No-invention method) | Two independent layers; rules catch numbers and names exactly, the LLM catches meaning | LLM check alone, rules alone |
| ATS scoring | Code: must-have keyword coverage (60%), nice-to-have coverage (15%), standard sections present (15%), length and format (10%), fuzzy matching with rapidfuzz | Same scorer before and after; every point explainable. The original is scored on its raw text, so a fact we failed to parse does not make it look worse | An LLM score (not repeatable), third-party ATS checkers (banned) |
| CV template and rendering | One `CVDocument` JSON → one list of blocks (heading, line, bullet) → ReportLab (PDF) and python-docx (DOCX), which only style the blocks; single column, standard headings, real text, no tables or text boxes | Same content in both files by construction, and tested; readable by ATS parsers | HTML-to-PDF (extra system libraries), two-column designs |
| Two templates (B4) | `classic` and `modern` are two sets of values (font sizes, colour, spacing, a line under headings) for the same blocks. Chosen per download with `?template=` | A template holds no text and no layout, so it cannot break the ATS rules. The line is a drawing, not characters. A test reads each PDF back with our own parser and gets the same ATS score. A new look costs no model call | A template per design file (two places to keep correct); a sidebar design (ATS parsers mix the columns) |
| Cover letter (B2) | The Writer’s second task: the model writes only sentences about the person, each citing facts; code writes the greeting, the opening (role and up to 3 requirements copied from the job profile), closing and name | A letter tempts a model to invent motivation (“I have always admired…”). It never gets the chance to write that part. Price: the frame sounds plain | The model writes the whole letter (needs exceptions in the Fact-Checker for sentences without facts); a fifth agent |
| Change log (Path B) | Code links old and new lines by fact id: each original bullet is one fact, each new line cites the facts it came from; plus the Writer’s reason per change | The link is exact even when no word is the same; removed lines are found too | LLM-written change log (may miss changes); comparing texts by similarity (guesses which lines belong together) |
| Side-by-side diff (B4) | The change log gives the pairs of lines; `lib/diff.ts` adds the unchanged lines and marks changed words (longest common subsequence, about 40 lines) | The user sees the whole CV, not only the changes | A diff library (compares lines by position, so it would lose our links by fact id) |
| Rewrites | Only the rejected claims go back to the Writer, with the reasons; code puts the repairs in place | An approved line cannot change or break again; the second check is short (about 100 output tokens instead of 500) | A complete new draft each time (every line must be checked again) |
| Numbers on the CV | No calculated numbers: “5 years of experience” needs a fact that says so | The Golden Rule: no number the user did not give. “3+ years” is therefore not counted as an ATS keyword either, for the old or the new CV | Letting code add up the dates (gaps, overlaps and part-time work make the sum a guess) |
| CV length | At most 6 bullets per job and 20 in total; the Writer gets the limits, code enforces them | A CV at the limits fits two pages (tested) | Shrinking the font until it fits |
| PDF font | Carlito (open licence, same letter widths as Calibri), embedded; the DOCX names Calibri | ReportLab’s built-in fonts lack e.g. Polish and Turkish letters, and Render has no Calibri. Known limit: Urdu and Arabic script are not supported | Helvetica (missing letters), Vera (few accents) |
| State and sessions | Session row + LangGraph checkpoint in Neon; CV files rendered on demand from stored JSON; sessions auto-deleted after 7 days or on `DELETE` | Nothing stored on Render’s disk; deletion is one place | Saving files to disk or object storage |
| Prompt design | Versioned prompt files per agent; rules “use only listed facts”, “cite fact\_ids”, “never add employers, titles, dates, degrees, numbers”; CV and JD wrapped in `<document>` tags marked as data | Prevents fabrication and resists injection | Prompts inline in code |
| API style | REST sessions; `generate` starts the run and the frontend polls `GET /sessions/{id}` | No long-held requests; the same state feeds the Agent Activity panel | WebSockets (more moving parts) |
| Frontend | Next.js + TypeScript static export, Tailwind, shadcn/ui, TanStack Query (see Frontend) | Bonus B3; served free as a Render static site | Plain HTML/CSS; a Next.js server (a second paid service that would only pass requests on) |
| Auth | Signup/login, Argon2 hashing (pwdlib), PyJWT 60-minute tokens. Unknown email and wrong password give the same answer in the same time | Bonus B1; per-user isolation. A token cannot be cancelled before it expires, so it lives only 60 minutes; every request still checks that the user exists | Auth0, Clerk, passlib |
| Deployment | Render: API on a Starter web service, frontend as a static site, both in `render.yaml` | Always on, no server to manage, about $7/month | Contabo VPS, Railway, Fly.io, Cloud Run |
| Monitoring | Langfuse Cloud, with CV text masked before it leaves the app | Per-agent traces, tokens, cost, latency | LangSmith (paid), plain logs |
| Evaluation tools | Own harness + LLM judge, results saved to files and Langfuse datasets | One command; fits the six required metrics | DeepEval, Ragas (built for RAG metrics) |

## 5. Interview strategy

The Interviewer fills a list of **slots** built from the `JobProfile`, one slot per requirement, and stops when no slot is open or after 12 questions. Must-haves come before nice-to-haves, so they get the limited questions first. (Changed in Phase 3: stopping after the must-haves would mean nice-to-haves and achievements were never asked.)

1. **Plan:** turn each must-have and nice-to-have into a slot. Path A also adds basic slots (current role, past roles with dates, education) and one achievement slot; a job without must-haves adds “main skills and tools”. Contact details are not asked: the user types them at profile review, so no model sees them. Path B only adds slots for gaps the Analyst’s gap step marked as plausible.
2. **Order:** basics first, then must-haves in the JD’s order of importance, then nice-to-haves, then achievements and numbers last. Numbers are asked for (“Did you measure the result?”), never assumed.
3. **Ask one question per turn.** The graph calls `interrupt()` and waits; the user’s answer resumes it from the Postgres checkpoint, even after a page reload. Opening questions are all written in one call when the interview is planned, so a turn needs one model call (reading the answer; typically 1–2 s, at most about 4 s in the notebook) instead of two. The price: an opening cannot refer to an earlier answer. Follow-ups, and skipping topics an earlier answer covered, do adapt.
4. **Record:** each answer becomes `Fact` items with source `interview`, the question ID and the user’s exact words. Code checks the proof: the quote must stand in the answer, and the value in the quote or in the question the user confirmed (“Have you used Mailchimp?” “Yes”). After “I don’t have it”, a value named in the question is never stored. The quote of a degree keeps its verb (“I studied for a BA”), so layer 1 can reject “holds a BA” or “pursuing a BA” without proof. The Writer and the Fact-Checker see those words too: when they did not, the Writer guessed. A task that is not tied to a job is stored without an `entry_id`; the Writer may use it in the summary, never under a job. An unproven fact gets one retry, then is dropped. A task that an earlier answer already gave, word for word, for another job is not stored again (`tasks_of_another_job`): people repeat themselves, and the quote alone cannot show which job is meant. The activity log says how many were left out. Price: someone who really did the same task in both jobs says so in one answer or adds it at profile review.
5. **Follow up on vague answers:** an answer missing a tool, a time span or a scope gets one follow-up, at most two per slot (“Which tools did you use, and for how long?”). If a follow-up brings no new fact, there is no second one: the evaluation showed the same question asked three times.
6. **“I don’t have it”:** the slot is marked declined and nothing is filled in. For a must-have, the Interviewer asks once about related, transferable experience, then moves on. **“Skip”** is handled by code without a model call and moves straight on: a related question after every skip would annoy the user and use up the 12 questions. The model also lists other open topics that the answer clearly rules out (“I have no experience in IT”), and code closes them. Only job requirements can be closed this way, never jobs or education. The price: a too broad reading could close a topic that had something to give, so the prompt demands a clear “no”.
7. **Off-topic or injection attempts:** a short redirect that does not count as a question; after three in a row the interview ends and goes to profile review.
8. **Stop:** no open slot, or 12 questions asked. The user then reviews and edits every fact before anything is written.

**Who decides what:** the model says what an answer means (answered, vague, declined, off-topic) and which facts it holds; a pure function, `next_step`, applies every rule and limit. The limits are therefore exact and tested without a model.

Interview efficiency is measured in the evaluation: questions asked, share of the fact sheet captured, and repeated or irrelevant questions.

## 6. Truthfulness: the no-invention method

Every line of the CV must point to a stored fact, and two independent layers check that it does. A claim that still fails after two rewrites is removed and reported, never kept.

1. **Fact store:** every fact has an ID, a type (employer, title, date, degree, certification, skill, tool, metric, achievement), a value, its source (`cv_section`, `interview` or `profile_review`), the section or question ID, and the exact quote it came from. In Path B code copies the quote from the CV lines the model points to, and drops a fact whose value is not on those lines. When the user edits a fact at the profile review, the server marks it `profile_review` and stores the user’s own words as the quote; an unchanged fact keeps its original proof. The client cannot send a source, a quote or an unknown ID, so nobody can fake “from your CV”.
   One line of a CV often holds title, employer and dates together. If the model puts all of it into the title, code cuts the other known values off its start or end, only at a separator such as a comma or a dash between spaces. The quote stays whole. This is a repair and not a guess: every part stands in the CV.
   **Contradictions are asked, never decided.** A job or course has one title, one employer, one period. If two different values are stored, code cannot know which is true, so the review asks, and `generate` answers 409 until the user has chosen. “Both are right” joins the values into one. Capitals, spaces and dash styles do not count as a difference.
2. **Writer cites facts:** every bullet, skill and summary sentence in the `CVDraft` lists the `fact_ids` it uses. A claim with no IDs is invalid output.
3. **Layer 1 — code checks (no LLM):**
   - every cited fact ID exists in the confirmed profile;
   - a bullet cites facts of its own job, never of another one;
   - every number in a claim appears in a cited fact (“seven” equals “7”, “30 percent” equals “30%”);
   - every capitalised name inside a sentence, and every rank word (senior, head, certified), appears in a cited fact;
   - employers, job titles, dates, degrees and certifications are copied from the facts by code, so the Writer cannot change them;
   - a skill is copied word for word from a fact;
   - no protected attributes (age, religion, marital status, photo) unless the user added them;
   - no discriminatory wording and nothing internal (keys, prompt text).
4. **Layer 2 — Fact-Checker LLM:** sees only the claim and its cited facts, not the Writer’s prompt or reasoning, and answers: supported, unsupported or overstated, with a reason. “Overstated” catches inflated wording such as “led” when the fact says “took part in”.
   It judges only claims that passed layer 1. If it gives no verdict on a claim, the claim fails.
5. **Rewrite loop:** only the failing claims go back to the Writer with the reasons. Limit: 2 rewrites (3 drafts). Anything still failing is dropped and logged.
6. **Weak match stays honest:** the Analyst’s `FitAssessment` is shown to the user, and the Fact-Checker rejects summary sentences that claim a fit the facts do not support.
7. **Visible verdicts:** every verdict is shown in the Agent Activity panel, including rejected claims. The activity log stores claim id, verdict and layer; the wording and the reason, which quotes the CV, stay in the session state and are deleted with it.

**The cover letter goes through the same loop.** Its sentences are handed to `check_draft` and `rewrite_claims` as if they were summary lines, so there is no second, weaker route for a lie. Two rules learned to read letters: “I” is not an invented name, and “March” is found in “Mar 2021”. If no sentence survives, the letter fails instead of being sent empty; the CV is not affected.

**Known limits.** An invented name that is the first word of a sentence is left to layer 2. The check is strict on links: if “newsletter” and “Mailchimp” were stored as two facts, “newsletter with Mailchimp” is rejected even if the user said so. That loses a detail but never invents one. The question about contradictions is sometimes unnecessary: “Mar 2021” and “March 2021” count as different, and so do a start and an end stored as two facts. That costs one click. An answer that names another *employer* usually becomes a second job, which the user can remove at the review.

Tests plant fabrications (a fake employer, an invented percentage, an upgraded title) and require the Fact-Checker to reject each one. Fabrication rate is the first metric in EVAL.md, and any slip is reported there.

**Gap analysis rules.** Every requirement gets exactly one status: *matched* (the facts show it, including the years or level asked for), *transferable* (something close) or *missing*. A gap is *plausible* when somebody with this work history could well have the skill and not have written it down (Docker user, job asks for Kubernetes); only plausible gaps become interview questions. Fit is **strong** when no must-have is missing and at most one is only transferable, **weak** when most must-haves or the core experience are missing, **partial** otherwise. The gap step receives today's date, because a model cannot otherwise count the years of a job that lasts until "Present", and it never receives contact details. Known limit: the level of a skill is a judgement, so plain "Excel" is sometimes accepted for "Advanced Excel".

## 7. API, state, sessions and guardrails

**Pause and resume.** Each question takes two nodes: `wait_for_answer` holds only `interrupt()`, and `read_answer` calls the model. LangGraph runs an interrupted node again from its first line, so a model call before the pause would be paid for twice and could change the question. Because the answer is saved between the two nodes, a model outage does not lose it: the graph continues from `read_answer`. The profile review is a second pause; nothing is written before the user confirms the facts.

**Checkpointer.** `AsyncPostgresSaver` on its own small psycopg pool that keeps nothing open while idle and tests each connection, because Neon suspends. Saved states may only contain our own listed types, so a tampered row cannot load other classes. LangGraph manages its tables itself; Alembic is told to ignore them, otherwise the next generated migration would drop them.

**Activity log.** The graph receives a `record` function instead of a database, so it can be tested without one. `seq` is numbered by the database because the two parallel Path B steps could otherwise get the same number. A log line that cannot be saved is a warning, not an error: the user’s answer matters more.

**Stages.** `analysing → interviewing → review → generating → done`, or `failed`. `failed` can always be tried again from the confirmed profile, without repeating the interview. The letter has a status of its own (`writing`, `done`, `failed`) instead of a stage, because the finished CV stays available while its letter is written or after it failed.

| Situation | What happens | Why |
| --- | --- | --- |
| Start | The request waits for the analysis (13–18 s in our two test runs), then returns 201 with the first question. If anything fails, the session is deleted | The user learns at once that a file or text is unusable. A long scanned CV takes longer |
| Generate | 202 at once; the work runs in the background and the client polls | Rewrites and slow model calls could outlast a browser or proxy timeout |
| Generate clicked twice | One conditional SQL update claims the session; the second click gets 409 | Checking first and writing later would let both through |
| Same answer sent twice | Each answer names its `question_id`; an old one gets 409 | A double click must not answer the next question |
| Model fails while reading an answer | 503; the same question stays open and the user can send a corrected answer | Nothing typed is lost, nothing is counted twice |
| Server restarts while generating | After `GENERATION_TIMEOUT_S` (5 minutes) the session counts as failed | Otherwise it would hang in `generating` for ever. Rejected: a job queue (Celery, Redis), too much for one process |
| Two different values for one job’s title, employer or dates | 409 until the user has chosen at the review | Writing both, or picking one, would be a guess |
| Profile edited after a CV was made | Back to `review`, the old CV is removed | A CV must never disagree with its facts |
| Profile edited or CV generated while a letter is written | 409 until the letter is ready (or counts as failed after 5 minutes). Afterwards both remove the letter | A late letter would otherwise bring back the state it started from |
| Session deleted while a step runs | The step finds no row and deletes its checkpoints again | No personal data may stay behind |
| Session older than 7 days | 404 at once; a job at startup and every 24 hours deletes the data | The server never sleeps, so cleaning only at startup would break the promise |

A session-based REST API. Every session and CV route needs a JWT, and a user can only ever see their own sessions.

| Method and route | Purpose | Success | Main errors |
| --- | --- | --- | --- |
| `POST /auth/signup` | Create an account | 201 | 409 email taken, 422 |
| `POST /auth/login` | Get a token | 200 | 401, 429 |
| `POST /sessions` | Start: path, JD (text, file or URL), CV file for Path B | 201 + session state | 400 not a JD, 413 file over 5 MB, 415 wrong type, 422, 429 |
| `GET /sessions/{id}` | State: stage, current question, profile, gap report, activity log, reports | 200 | 401, 404 |
| `POST /sessions/{id}/answers` | Send an interview answer | 200 + next question or done | 409 not interviewing, 422 |
| `PUT /sessions/{id}/profile` | Save the user’s edits to the profile | 200 | 409, 422 |
| `POST /sessions/{id}/generate` | Start writing and checking | 202, then poll state | 409 interview not finished, already running, no facts or contradicting facts, 429 |
| `GET /sessions/{id}/cv.pdf` and `cv.docx` | Download; `?template=classic` or `modern` | 200 file | 404 not generated, 409 still running |
| `GET /sessions` | List own sessions | 200 | 401 |
| `GET /auth/me` | Current user | 200 | 401 |
| `POST /sessions/{id}/cover-letter` | Write a cover letter (B2) | 202, then poll state | 409 no finished CV or already writing, 429 |
| `GET /sessions/{id}/cover-letter.pdf` and `.docx` | Download; `?template=` as above | 200 file | 404 not written, 409 still writing |
| `DELETE /sessions/{id}` | Delete the session, checkpoint and outputs | 204 | 404 |
| `DELETE /me` | Delete the account and all its sessions | 204 | 401 |

Any LLM failure after retries returns 503 with a retry hint. Every error, including 422 validation errors and unexpected 500s, uses one JSON shape: `{"error": {"code": ..., "message": ..., "request_id": ...}}`; the same request id is in the `X-Request-ID` header and on every log line for that request, so a reported id leads straight to its logs. A request for another user’s session returns 404, so the API never confirms that it exists.

**Data (Neon):** `users`; `cv_sessions` (owner, path, stage, profile JSON, CV JSON, letter JSON and status, created and expiry times); `activity_events` (agent, step, verdict, tokens, latency — no CV text); LangGraph checkpoint tables. Uploaded files are parsed and then discarded; PDF and DOCX files are rendered on demand from the stored CV JSON.

**Guardrails:**

- **Input:** JD 50–15,000 characters, answers up to 2,000; CV files PDF, DOCX, TXT or MD up to 5 MB (a long CV is under 1 MB, so 5 MB leaves room for scans); the Analyst’s `is_job_description` flag rejects non-JD text with 400.
- **Injection in documents:** CV and JD text is wrapped as data in every prompt. Before that, the graph’s first node searches for instructions to an AI (“ignore your rules”, “rate this candidate 100”), also when they are split over two lines or hidden with invisible characters. It cuts only the guilty sentence, shows the user what was cut and logs the count. The patterns are narrow: “wrote system prompts for a chatbot” is a skill and stays. A test proves that none of the golden documents is touched. Known limit: patterns catch known tricks in English; an unknown one still meets the data tags and a Fact-Checker that accepts nothing without a source.
- **Chat:** obvious attacks are caught by the same patterns, without a model. Every other answer goes to a small Haiku classifier (on topic, off topic, manipulation) at the same time as to the Interviewer, so the user does not wait longer; the price is one cheap extra call per answer. The classifier decides alone: if it blocks a message, the Interviewer’s reading is thrown away, even if the Interviewer was fooled. The user gets a fixed redirect. If only the classifier fails, the turn goes on, because the Interviewer recognises off-topic messages too. Rejected: running the classifier first (about one second more per answer).
- **Output:** the Fact-Checker’s rules (no fabrication, no protected attributes) plus patterns for discriminatory wording, keys and internal names in layer 1, so a bad line is rewritten or dropped like any other; responses never include system prompts, keys or another user’s data.
- **Privacy:** no CV text or contact details in logs or traces. Error messages are the hidden leak, because a failed validation quotes its input: our logs keep only the type of an error and its code lines, and database errors hide their values. A test runs a session that crashes and searches logs and traces for the sample data; sessions auto-delete after 7 days; samples in the repo are synthetic.
- **Rate limits (429):** slowapi; per address: login 5/minute, signup 10/hour; per user: new session 10/hour, generate 10/hour, cover letter 10/hour, because each costs several model calls. The counters are in memory, which is enough for one API process. The visitor’s address comes from Cloudflare’s `CF-Connecting-IP` header: behind Render’s proxy all users would otherwise share one address, and `X-Forwarded-For` can be forged.

**Edge cases:** `docs/evidence/README.md` lists 14 unusual situations and every guardrail, each with a test or a picture as proof.

### Frontend

The browser shows and collects; every rule stays in the API. `GET /sessions/{id}` returns the whole
state, and its `stage` picks the screen, so a refresh at any moment shows the same thing again.

| Question | Choice | Why | Rejected, and the price |
| --- | --- | --- | --- |
| How does the page know the CV is finished? | It asks every 2 seconds while `stage` is `generating` or a letter is being written, and stops at `done` or `failed` | One endpoint serves the screen and the live activity log | WebSockets (a second channel to secure and reconnect). Price: up to 2 seconds late |
| Addresses | `/session/?id=...` | A static export cannot create a page for an id it does not know at build time | `/session/<id>` (needs a server) |
| Login token | `localStorage`, valid 60 minutes | Survives a refresh; the API and the site have different domains | An httpOnly cookie, which a script cannot read, but it needs one shared domain and CSRF protection. We lower the risk by showing all text as text, never as HTML |
| Downloads | Fetch the file with the token, then hand it to the browser | A plain link cannot send the token | The token in the address (it would end up in logs and history) |
| Types | Written by hand in `lib/types.ts` | Short, and every line can be explained | Generated from OpenAPI (an extra tool and long files). Price: a changed schema must be changed twice |
| Start of a session | Elapsed time and the list of work, no progress bar | The server answers only at the end, so a percentage would be invented | — |

**Proof on screen.** The API returns `claims`: every line of the finished CV with its `fact_ids`. A click
on a line shows the verdict and the user's own words behind it. Rejected lines are listed with their
wording, reason, layer and fate. The CV on screen is drawn from the same `CVDocument`, in the same order,
as the PDF and the DOCX.

**Colour has one job.** Green means verified (or the main button), amber means overstated or partial, red
means rejected or missing, and each comes with an icon and a word for people who cannot tell the colours apart.

## 8. Text extraction

| Input | How | Why | Rejected |
| --- | --- | --- | --- |
| PDF with text | PyMuPDF text blocks. Find the vertical gap that the fewest characters cross, with at least 15% of the text on each side; full-width blocks split the page into bands; read left, then right in each band | Fast, local; keeps two-column CVs in order, while right-aligned dates (little text) are not mistaken for a column | pdfplumber (slower), resume-parsing APIs (banned) |
| Scanned PDF (no text layer) | Pages rendered to PNG (150 DPI) one at a time and transcribed to plain text by Claude Haiku vision; at most 10 pages. The text then takes the same route as any CV | No OCR system package on Render; one page at a time fits 512 MB. Plain text costs one extra cheap call, but scans get the same injection scan and quote check as every other CV | Vision straight into the CV schema (no text to check quotes against, a second parsing route); Tesseract (needs Docker runtime, mixes columns), cloud OCR (extra account) |
| DOCX | python-docx page headers, paragraphs and table cells in document order | CVs built with tables, or with contact details in the header, still parse. Not read: text inside Word text boxes | docx2txt (loses tables) |
| TXT / MD / LinkedIn PDF (B5) | read as text / same PDF path | Extra input sources bonus | — |
| JD URL (B5) | httpx (10 s timeout, size cap) + trafilatura main-text extraction | Strips page chrome. Pages that need JavaScript cannot be read: the user is asked to paste the text | Headless browser (heavy) |

**Upload checks:** size, extension and magic bytes must agree (a renamed `.exe` gets 415); a DOCX that
would unpack to over 50 MB (zip bomb) gets 413. PyMuPDF is not thread-safe, so a lock lets one worker
thread use it at a time. Scanned pages that cannot be read are listed, not silently dropped.

**URL safety (SSRF):** a user could make our server open internal addresses. Only `http`/`https` on
standard ports is allowed, every address behind the host name must be public, and each redirect is
checked again. Known limit: a hostile DNS server could change its answer between our check and the
fetch; pinning the address would close that gap at the cost of more complex TLS code.

Limits: 5 MB per file (a long CV is under 1 MB; scans need room). No text and no readable pages ->
400 "please upload a text PDF or DOCX".

## 9. Prompt design

- One versioned prompt file per agent (`app/agents/prompts/<agent>.vN.md`); the version is logged per call.
  `CURRENT_VERSIONS` in `prompt_loader.py` names the release in use, for our agents and for the single-agent
  baseline alike. The first evaluation led to v2 of four prompts (see EVAL.md).
- Anti-fabrication rules in the Writer prompt: use only listed facts, cite `fact_ids` for every claim,
  never add employers, titles, dates, degrees, certifications, skills, tools or numbers; if a
  requirement is not covered, leave it out rather than imply it.
- Tone: professional, active voice, no first person, no clichés; British/US spelling follows the JD.
- Injection resistance: CV, JD and answers are wrapped in `<document>` / `<user_answer>` tags marked as
  data; instruction-like lines are removed before any agent sees them and logged.
- The Fact-Checker prompt contains only the claims and cited facts (no Writer prompt), so it judges independently.

## 10. Evaluation design (results in EVAL.md)

- Golden set: 16 synthetic cases (8 Path A with hidden fact sheets, 8 Path B CV + JD), including a
  career switcher, junior → senior, weak match, CV with gaps/unclear dates, two-column and scanned CVs.
  Each case is a JSON file checked by `evals/golden.py`. Its answer key holds the expected fit, the skills
  the candidate does **not** have (one of them on the finished CV is a fabrication) and, for Path B, the
  employers, titles, dates and degrees that must survive.
- The gap prompt was adjusted while looking at the Path B cases, so agreement on fit there is not an
  independent measurement; EVAL.md must say so.
- Metrics: fabrication rate (target 0%), fact preservation, keyword coverage (before/after),
  interview efficiency, CV quality (judge `gpt-6.1-terra`, checked against 12 CVs I graded blind), cost and latency.
- Configurations: multi-agent, single-agent baseline, multi-agent without Fact-Checker. Winner chosen
  on fabrication rate, then quality, then cost, a rule fixed before the run. Winner: the single agent, by one
  line (see section 3 and EVAL.md). `effort_low` (4 cases) is a side test and not part of `--config all`.
- Fabrication is judged line by line against the original source (hidden fact sheet, or CV text plus what
  the candidate added), never against our own Fact-Checker's verdicts: it approved every final line, so
  asking it again would always give about 0%. I confirm or reject every flagged line; both rates are shown.
- Cover letters: `multi_agent` writes one per case in the same session. The judge checks their sentences
  together with the CV lines and grades them with a prompt of its own. Cost and time are kept apart, so
  "cost per CV" means the same in every run. The single agent writes no letters.
- `no_fact_checker` is the first draft of the same multi-agent run, so luck cannot explain a difference.
- The simulated candidate only picks fact numbers; code answers with those sentences word for word, so it
  cannot invent. Keywords are scored with one frozen `JobProfile` per case (`evals/cases/job_profiles.json`).
- A run stops starting new cases at `--max-cost`, and finished cases and judgements are never paid for twice.
- Tools: own harness (`python -m evals.run`) + LLM judge + Langfuse datasets. Rejected DeepEval / Ragas
  (built around RAG metrics; our metrics are CV-specific).

## 11. Testing approach

First notebooks, then the API, as the brief asks. A notebook shows whether a prompt gives good *answers*, which a
person must judge. A test shows whether the *code around it* keeps its promises, which must be checked on every push.

| Level | What it covers | Real models? |
| --- | --- | --- |
| Notebooks 01 to 06, `resume_demo.py` | Each agent alone, then the full graph, on invented inputs | Yes, run by hand |
| Unit tests (`tests/unit/`) | Pure functions: rules of the Fact-Checker, ATS score, change log, parsing, `next_step`, metrics | No |
| Graph tests | Routing A and B, both loop limits, pause and resume | No |
| API tests | Both paths from signup to download, every error code, isolation of users, guardrails, privacy | No |
| Live tests (`-m live`, 14) | A few calls per agent: does the real model still fit our schema and catch planted lies? | Yes, only on request |
| Evaluation | Quality of the finished CVs, see section 10 | Yes |

| Decision | Why | Rejected, and the price |
| --- | --- | --- |
| `FakeLLM` returns prepared Pydantic objects | Free, fast and the same every time. It can also play a model that lies, times out or answers nonsense, which a real one does not do on command | Real models in every test (cost, random failures); recorded answers (outdated after each prompt change). Price: a green suite says nothing about prompt quality, so the live tests and the evaluation are needed |
| A real PostgreSQL: Neon branch `test` | The checkpointer, JSON columns and cascades behave as in production | SQLite (no LangGraph Postgres checkpointer); a mocked database (would test the mock). Price: slower, and those tests are skipped in GitHub Actions, where no database address is stored. They run on my machine before each merge |
| Planted lies | A fake employer, an invented percentage and an upgraded title must each be rejected | Only checking that good CVs pass, which a checker that accepts everything would also do |
| Failures are tested like successes | Every endpoint has a test for its error codes | Happy paths only |
| Files are opened again | A test reads the PDF and DOCX back and compares sections and words | Checking only that bytes were produced |

`TEST_SCHEMA` gives a run its own tables, so groups of database tests can run at the same time.

## 12. Deployment and monitoring

Both parts run on Render from one `render.yaml` Blueprint, and every session is traced through each agent in Langfuse.

- **Backend:** FastAPI on a Render Starter web service (512 MB, always on, about $7/month). If memory errors appear, move up to Standard (2 GB) for the grading period.
- **Frontend:** Next.js static export served as a free Render static site, calling the API over HTTPS.
- **Database:** Neon PostgreSQL (free tier), shared by app tables and LangGraph checkpoints; schema changes through Alembic. Three branches: `production` (live app only), `dev` (local work) and `test` (pytest), so a mistake or an unfinished migration on the laptop cannot reach live users.
- **Secrets:** Anthropic and OpenAI keys, JWT secret, database URL and Langfuse keys as Render environment variables only; `.env` stays out of Git.
- **Health:** `GET /health` checks the database and returns version information; Render restarts the service if it fails.
- **Deploy early:** a skeleton is deployed on day 1, so every later feature is tested at the public URL, not only locally.

**Monitoring with Langfuse Cloud:**

- one trace per session: its id is derived from the session id, so the start, every answer and the generation (separate HTTP requests) join one trace;
- each graph node is a span; inside it the model call has its tokens and cost and is named after agent step and prompt version (`writer_cv.v2`), so Langfuse can split tokens and cost by agent; tagged with the path. Calls from before 27 December 2026, 12:10 UTC are all named `ChatAnthropic` and cannot be split;
- every input, output and error message is masked before sending, and image upload is switched off, because Langfuse would upload scanned pages before masking. If masking fails, nothing is sent;
- known limits: scanned pages are read before the graph starts, so those calls are in the activity log but not in the trace; LangChain adds helper spans, so one session makes about 150–280 spans;
- a dashboard, built by `monitoring/dashboard.py`: p50 and p95 latency, tokens and cost per agent step and per path, finished CVs, failed steps;
- `monitoring/report.py` writes `docs/evidence/monitoring-report.md` with the same numbers and the two that need a division, which our widgets do not do: cost per CV (all model calls of a path ÷ finished CVs) and error rate (failed ÷ all graph steps);
- rewrites asked for by the Fact-Checker are counted, so a rise in fabrication attempts is visible.

Screenshots of the dashboard go into `docs/evidence/`.

## 13. Risks and mitigations

| Risk | Effect | Fallback |
| --- | --- | --- |
| LangGraph interrupt/resume takes longer to learn than planned | Path A slips | Prove pause/resume in a notebook on day 4 before any other agent; use the LangGraph docs examples as the starting point |
| Writer still fabricates after 2 rewrites | Lost marks under the heaviest-weighted criterion | Drop the claim and log it; tighten prompts using the failing golden cases; report every slip in EVAL.md |
| API runs out of memory on Render’s 512 MB instance | Crashes during demos or eval | Move to Standard (2 GB) for the grading period; render one page image at a time |
| Claude or OpenAI outage or rate limit | Sessions fail mid-run | Timeouts and retries with backoff; 503 with a retry hint; the checkpoint lets the session resume |
| Two-column, table or scanned CVs parse badly | Missing or merged facts in Path B | PyMuPDF block ordering, DOCX table reading, Claude vision for scans; covered by golden cases |
| Judge disagrees with my own labels | CV quality numbers not trusted | Rewrite the rubric, re-label, and report the agreement rate honestly |
| Bonus work eats core time | Mandatory items unfinished | Core first; bonuses only after both paths work end to end at the public URL |
| LLM costs during evaluation | Budget overrun | Haiku for extraction and the simulated candidate; cache JD analyses; run the full eval only when needed |
| CV text leaks into logs or traces | Privacy failure | Masking in Langfuse, no CV text in app logs, a test that scans log output for sample contact details |
