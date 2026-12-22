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
