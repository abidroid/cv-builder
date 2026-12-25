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
