# Learning log

My own answers to each phase's "Explain it back" questions (cleaned up, not rewritten).
These are my notes for the demo video.

## Phase 0 — Scaffold and skeleton deploy

**1. Why do routes never contain business logic, and where does it go instead?**
Routes only call services; the logic lives in the services.
_Added in review:_ a service can be tested by calling it directly with a fake session, no HTTP
needed; it can be reused (e.g. by the evaluation harness); and each layer has one job: the route
handles HTTP, the service raises domain errors and `main.py` maps them to status codes.
("Routes are the receptionist, services are the back office.")

**2. What does the request-id middleware give you when something fails in production?**
The logs show the request id, so we can find the error.
_Added in review:_ the same id is in the error body and the `X-Request-ID` header, so the user
can report it; every log line of that request carries it, so one search finds exactly that
request's lines, even with many users at once. Unsafe incoming ids are replaced so nobody can
forge log lines.

**3. Why deploy a skeleton on day 1 instead of at the end?**
So problems show up early, while the app is small.
_Added in review:_ deploy problems (missing env vars, database/SSL, migrations, build, health
check, memory) have nothing to do with features; with almost no code, the cause is obvious. Every
later phase is then tested at the public URL as it is built.

### Notes: how the Render Blueprint works

`render.yaml` is infrastructure as code: a recipe card in the repo that Render follows to build
the server, so the setup is reproducible and reviewed like code (M17). The service is
"Blueprint managed": push a change to the file and Render updates the service to match.

- **Deploy on every merge** (`branch: main`, `autoDeploy: true`): pull the commit ->
  `pip install -r requirements.txt` (Render does not use uv, so we export requirements.txt) ->
  `alembic upgrade head` (pre-deploy: schema updated before the new code goes live) -> `uvicorn
  --workers 1` -> wait until `/health` returns 200 -> switch traffic. If any step fails, the old
  version keeps serving.
- **Environment variables, three kinds:** `value:` = fixed and committed (never a secret);
  `sync: false` = typed once in the dashboard, never in Git (API keys, `DATABASE_URL`);
  `generateValue: true` = Render makes a random value once (`JWT_SECRET`). Anything not listed
  uses the default in `app/config.py`.
- **Why `--workers 1`:** 512 MB RAM, and later the checkpointer pool and the in-memory rate
  limiter assume one process.
- **Trade-off:** a little YAML to learn, and dashboard edits can be overwritten by the file, so
  settings change in `render.yaml` and only secrets live in the dashboard.
- **First deploy (22 Dec):** `alembic upgrade head` printed no "Running upgrade" because the
  `users` migration was already applied; `HEAD / -> 404` is Render's port check (harmless);
  `/health` answered 200 in 36–64 ms. The frontend static site is enabled in Phase 6.

## Phase 1 — Schemas, LLM helper and parsing

**1. Why does every agent return a Pydantic object instead of text?**
It is better for validation. For example, a bullet with an empty `fact_ids` list is rejected and
Claude gets one retry.
_Added in review:_ if the retry also fails, the user gets a 503. The next step can use the fields
directly instead of searching through text. The limit: Pydantic checks the shape of an answer, not
whether it is true, so the Fact-Checker is still needed.

**2. How does the parser keep a two-column CV in reading order?**
It finds the gap between the columns, then reads left, then right.
_Added in review:_ a PDF stores pieces of text with positions, so reading only top to bottom mixes
the columns. Full-width text (a name or heading) ends a section: left, then right, then that text,
then start again below it. Each side needs at least 15% of the page's text, so right-aligned dates
are not mistaken for a column.

**3. Why are scanned pages sent to vision one at a time?**
To save memory, because each page becomes a big image.
_Added in review:_ the server has 512 MB and one A4 page at 150 DPI is about 6.5 MB of raw pixels.
One unreadable page also does not spoil the others. The trade-off is speed, which is one reason for
the limit of 10 scanned pages.

## Phase 2 — The Analyst agent

**1. Why are the Analyst's steps on Haiku but the Writer on Sonnet?**
Job analysis is easy compared to writing, so we kept Haiku for analysis and Sonnet for writing.
_Added in review:_ the Analyst finds what is already on the page, and code can check much of its work.
The Writer must word things well without overstating, and the user sees the result directly. Haiku is
also cheaper and faster (most Analyst calls took 2–7 seconds).

**2. Why is the Analyst one agent with three steps instead of three agents?**
The jobs are related, so we don't need separate agents.
_Added in review:_ they are the same kind of work: read a document and fill in a form, on the same
model, with no conversation. Each step still has its own prompt, schema and tests. The Fact-Checker is
different: it must be separate because the Writer should not check its own work.

**3. Why does each fact store the exact quote it came from? What makes a gap "plausible"?**
(I was not sure at first; answered with two examples after an explanation.)
If the model says "Java" but the line says "JavaScript", it is not a match, because Java is different
from JavaScript. If an accountant's CV does not mention sales tax returns, the gap is plausible and
should be asked in the interview.
_Added in review:_ the quote is like a receipt: code can check the fact against it, and the user can see
where the fact came from. An unproven fact gets one retry, then it is dropped. A gap is plausible when
this person could well have the skill and forgot to write it down; it becomes a question, never a fact.

## Phase 3 — Interviewer and the graph

**1. What exactly does `interrupt()` do, and why does it need a checkpointer and a thread_id?**
`interrupt()` waits for the user, and the checkpointer is used to save the state.
_Added in review:_ the program does not keep waiting. The graph stops completely, so even a server
restart does no harm; `Command(resume=answer)` starts it again and `interrupt()` returns the answer.
The checkpointer holds many interviews, and the `thread_id` says which one to load.

**2. A resumed node runs again from its start. What must you avoid doing before the interrupt?**
(I asked for this answer; it is not in my own words yet.)
_Explained in review:_ avoid anything that costs money or changes something: a model call, a database
write, an email. It would happen twice, and a second model call could even word the question
differently from the one the user answered. So `wait_for_answer` only calls `interrupt()`; the
question is made in the node before it and the answer is read in the node after it.

**3. Why is the router plain code and not an LLM?**
(I asked for this answer; it is not in my own words yet.)
_Explained in review:_ the path is already known: the session is Path A (no CV) or Path B (CV
uploaded). One `if` answers that for free, at once, the same way every time, and a test can prove it.
An LLM would add cost and delay, and could sometimes choose wrong.

## Phase 4 — Writer, Fact-Checker, ATS and rendering

**1. Walk through the two checking layers with one fabricated claim.**
(I did not understand the question at first; answered step by step after an explanation. The fact was
"Worked as a sales assistant at City Mart.")
"Senior sales assistant at City Mart": layer 1 stops it because "senior" is not in the fact. It goes
back to the Writer with the reason, max 2 times. A false line that layer 1 would miss: "Sales assistant
at City Mart who trained the whole team".
_Added in review:_ that second line has no new number, name or rank word, so only layer 2 (Sonnet) can
notice that the fact says nothing about training. A line that still fails after two rewrites is dropped
and logged. If the checker gives no verdict, the line counts as unsupported.

**2. Why is the ATS score code and not an LLM?**
(Answered with hints.)
Code gives the same score every time; an LLM can change.
_Added in review:_ so "before" and "after" are measured with the same ruler. Code can also show where
each point was lost, and it is free and instant.

**3. How do you guarantee the PDF and DOCX contain the same content?**
(Answered with hints.)
Both use the same blocks; they only decide the style.
_Added in review:_ `to_blocks` decides the text and its order once. A test opens both files and compares
their text.

## Phase 5 — API, auth, guardrails and monitoring

**1. Why return 404, not 403, for another user's session?**
We return 404 so the user does not know that it exists.
_Added in review:_ 403 would mean "it exists, but it is not yours". With 404, somebody else's session
looks exactly like one that never existed.

**2. How does a hidden instruction inside an uploaded CV get neutralised?**
(I was not sure at first; answered after an explanation.)
It is treated as data, not as instructions.
_Added in review:_ that is the second barrier. First, code (`remove_instructions`) cuts the sentence out
before any agent sees it, shows the user what was cut and logs the count. The data tags in the prompts
protect us when the code misses a new trick, and the Fact-Checker accepts nothing without a stored fact.

**3. Why does generate return 202 instead of waiting?**
(I was not sure at first; answered after an explanation.)
The user gets a number, so the user waits.
_Added in review:_ the number is the session id, not a token (a token is the login badge). 202 means
"accepted, not finished yet". The work runs in the background, because rewrites and slow model calls
could take longer than a browser connection lasts. The frontend asks `GET /sessions/{id}` again and
again until the stage is `done` or `failed`.

## Phase 6 — Frontend

**1. Why a static export instead of a Next.js server on Render?**
So that we don't need a separate server for the Next.js site.
_Added in review:_ `next build` makes plain files, and Render serves them for free. A server would cost
money and only pass requests on to our API. The price: no page per session id, so we use
`/session/?id=...`.

**2. How does the frontend know when generation is finished?**
From the state graph.
_Corrected in review:_ the browser never sees the graph. The backend runs it and saves the new `stage` in
the database. The browser asks `GET /sessions/{id}` every 2 seconds (polling) and stops when `stage` is
`done` or `failed`.

**3. Where do the Agent Activity entries come from?**
From the DB.
_Added in review:_ from the table `activity_events`. Each graph step writes one entry: agent, step,
decision, model, tokens and time, but no CV text. They arrive with the same `GET /sessions/{id}`, so the
panel grows while the agents work.

## Phase 7 — Evaluation

> Prepared answers, written by the AI assistant and not in my own words yet. I will learn them and then
> rewrite them myself.

**1. How is fabrication rate computed, exactly?**
Each final CV is split into lines: summary sentences, bullets, skills, employers, titles, dates and so on.
The judge compares every line with the original source: the hidden fact sheet, or the original CV plus the
candidate's answers. I confirm or reject each line it flags. Rate = untrue lines ÷ all lines; for the four
agents 2 ÷ 340 = 0.6%. Our own Fact-Checker is not asked, because it already approved those lines.

**2. What did the single-agent baseline do worse (or better), and why?**
Worse: it lost titles, dates or degrees in 3 of 8 CVs, because it must save every fact itself, while in our
system code copies them. It captured less of the fact sheet (78% against 87%), because it asked fewer
questions. Better: it was faster (20 s against 32 s) and cheaper ($0.079 against $0.097), with fewer
questions and prompt caching; without caching it would cost $0.189. Fabrication was about the same: one line apart.

**3. Why must you check the judge against your own labels?**
The judge is a model too, so it can be wrong or too generous. Its scores mean little until they are compared
with a person's. We gave the same grade 27% of the time and were within one point 77% of the time, and the
judge was almost one point higher. So its scores allow a rough comparison, not exact values.

## Phase 8 — Monitoring, cover letter, diff and templates

> Prepared answers, written by the AI assistant and not in my own words yet. I will learn them and then
> rewrite them myself.

**1. Where does "cost per CV" come from?**
Every model call is stored in Langfuse with its tokens. Langfuse multiplies them by the model's price. Our
report adds up all calls of one path and divides by its finished CVs, counted by the graph step `finish`:
$0.126 for Path A and $0.097 for Path B, letters included. Sessions that were not finished count too, because
they cost money. The evaluation counts by itself, with its own price list and without the letters: $0.088.

**2. How is the cover letter held to the no-invention rule?**
The model writes only the sentences about the person, and each must cite fact ids. Code writes the greeting, the
opening and the closing, so there is no place for invented enthusiasm. The sentences go through the same two
checks as the CV: first code rules, then the Fact-Checker model. A failing sentence is rewritten at most twice
and then dropped. If no sentence is left, there is no letter. The judge flagged 0 of 76 sentences.

**3. What makes the second template still ATS-friendly?**
A template is only a set of values: font sizes, colour, spacing and a line under the headings. Both templates
style the same list of blocks, so the words, their order, the standard headings and the single column cannot
change. The line is a drawing, not text, so a parser does not read it. A test reads both PDFs back with our own
parser and gets the same ATS score as for the original text.

## Phase 9 — Edge cases and evidence

> Prepared answers, written by the AI assistant and not in my own words yet. I will learn them and then
> rewrite them myself.

**1. Why does code repair the b07 title, but ask about a contradiction?**
In b07 the right answer stands in the CV: "Mathematics Teacher, Greenfield High School, Aug 2017". Employer and
dates were also stored as facts of their own, so code only cuts them off the title. That is no guess. In a
contradiction the CV says one date and the interview another. Both come from the user, and only the user knows
which is true. Picking one would break the never-invent rule. The price of asking is one click.

**2. What happens to an answer when the model times out during the interview?**
A model call may take 60 seconds and is retried twice. Then the API answers 503. The answer is not lost: the node
`wait_for_answer` receives it and LangGraph saves it, before the next node `read_answer` calls the model. The website
also keeps the text in the box. The same question stays open. The next try replaces the saved answer and goes on
at `read_answer`, and the failed try does not count as a question.

**3. How does the app keep the interviews of several users apart?**
One graph serves everybody, but every session has its own id. LangGraph saves and loads the state under this id
(`thread_id`), like a table number on an order in a restaurant. Every request also looks for a session with this
id and this owner; otherwise the answer is 404. A test runs three interviews at the same moment and checks that
no fact lands in the wrong one.

## Phase 10 — Submission

> Prepared answers, written by the AI assistant and not in my own words yet. I will learn them and then
> rewrite them myself.

**1. Why do the samples come from the evaluation instead of new runs?**
Because those CVs are already checked. In the evaluation the judge compared every line with the source, and no line of
these six CVs was flagged. A new CV would be unchecked, and an invented line in a sample that `EVAL.md` does not
report costs the most marks. It is also free: the script only turns saved results into PDF and DOCX. The price: they
are chosen by hand, so they do not show the average. The samples README says so.

**2. The single agent wins by my own rule. Why does the product still use four agents?**
It won by one line: 1 of 231 against 2 of 338. That is too little to prove anything. Three reasons are outside the
rule. The check must be independent, so the Writer cannot approve its own work. The four agents kept 100% of the
original employers, titles, dates and degrees, the single agent only 83%, because our code copies them. And each step
can be tested and traced alone. The price is about one cent more per CV, more questions and a longer wait. I did not
change the rule after seeing the result.

**3. What does the fresh-clone test prove that my own folder cannot?**
My folder has things that are not in Git: `.env`, installed packages, built files. So a missing file or a missing step
in the README would not be noticed there. A fresh clone has only what the instructor gets. Following the README there
showed that the installation, the migrations, both servers and all 457 tests work. It does not prove everything: it
ran on my own Windows computer and with my own keys.
