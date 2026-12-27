"""The cover letter: the same truth loop as the CV, and its own place in the API."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pymupdf
import pytest
from langgraph.types import Command
from sqlalchemy import update

from app.agents.writer import RewrittenClaims
from app.config import settings
from app.exceptions import InvalidStageError, LLMOutputError
from app.llm import FakeLLM
from app.models import CVSession
from app.schemas.letter import CoverLetter
from app.services import session_service
from tests.builders import (
    claim,
    judge,
    make_draft,
    make_job,
    make_letter,
    make_plan,
    make_profile,
)
from tests.conftest import GraphHarness
from tests.test_graph_routing import PATH_A, steps
from tests.test_sessions_path_a import (
    DRAFT,
    TABLEAU,
    MakeUser,
    Sessions,
    UseModels,
    answer,
    finish_interview,
    make_row,
    start,
)

CV = (make_draft(skills=[claim("c1", "Power BI", "f5")]), judge(c1="supported"))
HONEST = claim("c1", "At Northwind Retail I make weekly Power BI dashboards.", "f2", "f4")
PLANTED = claim("c2", "At Google I led 40 people.", "f7")


def sentences(letter: CoverLetter) -> list[str]:
    """List the sentences that the model wrote."""
    return [item.text for part in letter.body for item in part]


async def finish_cv(harness: type[GraphHarness], *letter_answers: object) -> GraphHarness:
    """Run a session up to the finished CV; the script goes on with the letter."""
    run = harness(FakeLLM(make_job()), FakeLLM(make_plan("s4"), *CV, *letter_answers))
    await run.send(PATH_A)
    for _ in range(5):
        await run.answer("skip")
    await run.send(Command(resume=make_profile().model_dump()))
    return run


async def test_letter_is_written_only_on_request(
    harness: type[GraphHarness], caplog: pytest.LogCaptureFixture
) -> None:
    run = await finish_cv(harness, make_letter(HONEST, requirements=("r1",)), judge(c1="supported"))
    assert await run.waiting_in() == ()
    assert (await run.state()).letter is None

    with caplog.at_level(logging.WARNING):
        state = await run.ask_for_letter()

    letter = state.letter.document
    assert sentences(letter) == [HONEST.text]
    assert letter.opening.endswith("points of your job posting: Power BI.")
    assert letter.contact.full_name == "Sana Example"
    assert steps(run)[-2:] == ["write cover letter", "check letter"]
    assert state.document.skills == ["Power BI"]  # the CV stays as it was
    assert "deserializ" not in caplog.text.lower()


async def test_planted_lie_is_dropped_after_two_rewrites(harness: type[GraphHarness]) -> None:
    def again(text: str) -> tuple[RewrittenClaims, ...]:
        return (RewrittenClaims(claims=[claim("c2", text, "f7")]),)

    # Every version breaks a code rule, so the model is asked about c1 only.
    run = await finish_cv(
        harness,
        make_letter(HONEST, PLANTED),
        judge(c1="supported"),
        *again("At Google I counted stock."),
        *again("I counted stock 40 times."),
    )

    state = await run.ask_for_letter()

    assert state.letter.rewrites == settings.max_rewrites
    assert sentences(state.letter.document) == [HONEST.text]
    assert [(r.draft, r.action) for r in state.letter.rejected] == [
        (1, "rewritten"),
        (2, "rewritten"),
        (3, "dropped"),
    ]
    assert "Google" in state.letter.rejected[0].verdict.reason
    assert "Google" not in " ".join(entry.model_dump_json() for entry in run.activity)


async def test_letter_without_a_true_sentence_fails(harness: type[GraphHarness]) -> None:
    run = await finish_cv(harness, make_letter(PLANTED), RewrittenClaims(claims=[]))

    with pytest.raises(LLMOutputError):
        await run.ask_for_letter()

    state = await run.state()
    assert state.letter.document is None
    assert state.document is not None


async def test_new_cv_removes_the_old_letter(harness: type[GraphHarness]) -> None:
    run = await finish_cv(harness, make_letter(HONEST), judge(c1="supported"), *CV)
    await run.ask_for_letter()

    state = await run.write_again(make_profile())

    assert state.letter is None
    assert await run.waiting_in() == ()


# --- Over HTTP --------------------------------------------------------------------


async def generate_cv(
    api: httpx.AsyncClient, use_models: UseModels, ada: dict[str, str], *letter_answers: object
) -> str:
    """Bring a session to stage ``done`` and return its address."""
    use_models(
        FakeLLM(make_job()),
        FakeLLM(make_plan("s4"), TABLEAU, DRAFT, judge(c1="supported"), *letter_answers),
    )
    state = (await answer(api, ada, (await start(api, ada)).json(), "I know Tableau")).json()
    url = f"/sessions/{(await finish_interview(api, ada, state))['id']}"
    early = await api.post(f"{url}/cover-letter", headers=ada)
    assert (early.status_code, early.json()["error"]["code"]) == (409, "invalid_stage")
    assert (await api.post(f"{url}/generate", headers=ada, json={})).status_code == 202
    return url


async def test_letter_from_request_to_files(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    ada = await make_user("ada@example.com")
    letter = make_letter(claim("c1", "I know Tableau.", "f1"))
    url = await generate_cv(api, use_models, ada, letter, judge(c1="supported"))
    assert (await api.get(url, headers=ada)).json()["letter"] is None
    missing = await api.get(f"{url}/cover-letter.pdf", headers=ada)
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "letter_not_generated")

    accepted = await api.post(f"{url}/cover-letter", headers=ada)
    done = (await api.get(url, headers=ada)).json()

    assert (accepted.status_code, accepted.json()["letter_status"]) == (202, "writing")
    assert (done["stage"], done["letter"]["status"]) == ("done", "done")
    assert done["letter"]["document"]["body"][0][0]["fact_ids"] == ["f1"]
    assert done["letter"]["fact_check"]["verdicts"][0]["verdict"] == "supported"
    assert done["cv"]["skills"] == ["Tableau"]
    for template in ("classic", "modern"):
        look = {"template": template}
        pdf = await api.get(f"{url}/cover-letter.pdf", headers=ada, params=look)
        word = await api.get(f"{url}/cover-letter.docx", headers=ada, params=look)
        cv = await api.get(f"{url}/cv.pdf", headers=ada, params=look)
        assert [r.status_code for r in (pdf, word, cv)] == [200, 200, 200]
        with pymupdf.open(stream=pdf.content) as opened:
            assert "I know Tableau." in opened[0].get_text()
    wrong = await api.get(f"{url}/cv.pdf", headers=ada, params={"template": "comic"})
    assert wrong.status_code == 422

    # New facts make the letter outdated, exactly like the CV.
    edit = {"contact": done["profile"]["contact"], "facts": [{"type": "tool", "value": "Excel"}]}
    edited = await api.put(f"{url}/profile", headers=ada, json=edit)
    assert edited.json()["letter"] is None
    assert (await api.get(f"{url}/cover-letter.pdf", headers=ada)).status_code == 404


async def test_failed_letter_leaves_the_cv_alone(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    ada = await make_user("ada@example.com")
    letter = make_letter(claim("c1", "I know Tableau.", "f1"))
    url = await generate_cv(api, use_models, ada, LLMOutputError(), letter, judge(c1="supported"))

    await api.post(f"{url}/cover-letter", headers=ada)
    failed = (await api.get(url, headers=ada)).json()
    await api.post(f"{url}/cover-letter", headers=ada)
    again = (await api.get(url, headers=ada)).json()

    assert (failed["stage"], failed["letter"]["status"]) == ("done", "failed")
    assert failed["cv"]["skills"] == ["Tableau"]
    assert failed["activity"][-1]["decision"] == "failed: llm_output_invalid"
    assert (await api.get(f"{url}/cv.pdf", headers=ada)).status_code == 200
    assert again["letter"]["status"] == "done"


async def test_letter_in_the_making_blocks_changes_until_it_is_clearly_dead(
    make_user: MakeUser, db_sessionmaker: Sessions
) -> None:
    await make_user("ada@example.com")
    row = await make_row(db_sessionmaker, stage="done")

    async def ask() -> None:
        async with db_sessionmaker() as db:
            await session_service.claim_letter(db, row.owner_id, row.id)

    async def generate() -> None:
        async with db_sessionmaker() as db:
            await session_service.claim_generation(db, row.owner_id, row.id, "classic")

    # A double click: one wins.
    clicks = await asyncio.gather(ask(), ask(), return_exceptions=True)
    assert [type(result) for result in clicks if result] == [InvalidStageError]
    with pytest.raises(InvalidStageError):
        await generate()

    async with db_sessionmaker() as db:
        long_ago = datetime.now(UTC) - timedelta(hours=1)
        await db.execute(update(CVSession).values(updated_at=long_ago))
        await db.commit()
    await generate()
