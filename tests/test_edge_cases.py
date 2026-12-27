"""Edge cases from the brief that no other test covers. See docs/evidence/README.md."""

import asyncio
import io
import re
from collections.abc import Awaitable, Callable

import docx
import httpx
import pymupdf

from app.agents.prompt_loader import USER_ANSWER
from app.config import settings
from app.graph import Pipeline
from app.llm import FakeLLM
from app.parsing.extract import extract_text
from app.rendering.cv_document import build_document
from app.rendering.docx import render_docx
from app.rendering.pdf import render_pdf
from app.schemas.checks import Judgements
from app.schemas.cv import Claim, DraftEntry
from app.schemas.documents import PageTranscription
from app.schemas.gap import FitAssessment
from app.schemas.interview import AnsweredFact, AnswerReading, QuestionPlan
from app.schemas.job import JobProfile
from app.schemas.profile import CandidateProfile, ExtractedCV, ExtractedFact
from app.schemas.state import CVState
from tests.builders import (
    JD,
    NO_CONTACT,
    claim,
    judge,
    make_draft,
    make_fact,
    make_gaps,
    make_job,
    make_plan,
    reading,
    tool,
)
from tests.conftest import GraphHarness
from tests.test_graph_routing import HaikuBySchema
from tests.test_sessions_path_a import answer, start
from tests.test_sessions_path_b import FILES, cv_fact, upload

UseModels = Callable[[FakeLLM, FakeLLM], Pipeline]
MakeUser = Callable[[str], Awaitable[dict[str, str]]]


def text_of(pdf: bytes) -> str:
    """Return the text of a PDF."""
    with pymupdf.open(stream=pdf) as opened:
        return "\n".join(page.get_text() for page in opened)


async def test_cv_and_interview_contradict_each_other(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    ada = await make_user("ada@example.com")
    parsed = ExtractedCV(
        contact=NO_CONTACT,
        facts=[
            cv_fact("title", "Data Analyst", 1),
            cv_fact("employer", "Northwind Retail", 2),
            cv_fact("date", "2019 - 2021", 3),
        ],
    )
    said = "I was there from 2020 to 2021 and used Power BI"
    corrected = AnsweredFact(type="date", value="2020 to 2021", entry_id="exp1", quote=said)
    sonnet = FakeLLM(
        make_plan("s1"),
        reading("answered", tool("Power BI", said), corrected),
        make_draft(skills=[claim("c1", "Power BI", "f4")]),
        judge(c1="supported"),
    )
    use_models(HaikuBySchema(make_job(), parsed, make_gaps("r1")), sonnet)
    cv = b"Data Analyst\nNorthwind Retail\n2019 - 2021"
    state = (await upload(api, ada, "cv.txt", cv)).json()
    url = f"/sessions/{state['id']}"
    review = (await answer(api, ada, state, said)).json()

    # Nobody has decided yet, so nothing is written.
    dates = [fact for fact in review["profile"]["facts"] if fact["type"] == "date"]
    assert [(d["value"], d["source"]) for d in dates] == [
        ("2019 - 2021", "cv_section"),
        ("2020 to 2021", "interview"),
    ]
    refused = await api.post(f"{url}/generate", headers=ada, json={})
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "invalid_stage")
    assert "more than one date" in refused.json()["error"]["message"]
    assert (await api.get(url, headers=ada)).json()["stage"] == "review"

    # The user chooses the answer from the interview.
    facts = [
        {key: fact[key] for key in ("id", "type", "value", "entry_id")}
        for fact in review["profile"]["facts"]
        if fact["id"] != dates[0]["id"]
    ]
    edit = {"contact": NO_CONTACT.model_dump(), "facts": facts}
    assert (await api.put(f"{url}/profile", headers=ada, json=edit)).status_code == 200
    assert (await api.post(f"{url}/generate", headers=ada, json={})).status_code == 202

    pdf = text_of((await api.get(f"{url}/cv.pdf", headers=ada)).content)
    word = docx.Document(io.BytesIO((await api.get(f"{url}/cv.docx", headers=ada)).content))
    for text in (pdf, "\n".join(p.text for p in word.paragraphs)):
        assert text.count("2020 to 2021") == 1
        assert "2019" not in text


async def test_scanned_cv_reaches_the_review(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    ada = await make_user("ada@example.com")
    page = PageTranscription(readable=True, text="Skills\nSQL")
    parsed = ExtractedCV(contact=NO_CONTACT, facts=[cv_fact("tool", "SQL", 2, None)])
    use_models(HaikuBySchema(page, make_job(), parsed, make_gaps(others=("r1",))), FakeLLM())

    response = await upload(api, ada, "scan.pdf", (FILES / "scanned.pdf").read_bytes())

    state = response.json()
    assert (response.status_code, state["stage"]) == (201, "review")
    assert [fact["value"] for fact in state["profile"]["facts"]] == ["SQL"]
    assert state["activity"][0]["step"] == "read scanned pages"


async def test_longest_job_description_is_accepted_and_one_more_character_is_not(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    ada = await make_user("ada@example.com")
    use_models(FakeLLM(make_job()), FakeLLM(make_plan("s4")))
    longest = JD + "x" * (settings.jd_max_chars - len(JD))

    accepted = await start(api, ada, jd_text=longest)
    refused = await start(api, ada, jd_text=longest + "x")

    assert accepted.status_code == 201
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "invalid_input")


async def test_weak_match_is_said_openly(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    ada = await make_user("ada@example.com")
    parsed = ExtractedCV(contact=NO_CONTACT, facts=[cv_fact("skill", "Baking", 2, None)])
    gaps = make_gaps(others=("r1", "r2"))
    gaps.assessment = FitAssessment(fit="weak", reason="Both must-haves are missing.")
    use_models(HaikuBySchema(make_job(("SQL", "Power BI")), parsed, gaps), FakeLLM())

    state = (await upload(api, ada, "cv.txt", b"Skills\nBaking")).json()

    assert state["gap_report"]["assessment"] == {
        "fit": "weak",
        "reason": "Both must-haves are missing.",
    }
    assert {item["status"] for item in state["gap_report"]["items"]} == {"missing"}
    assert (await api.get("/sessions", headers=ada)).json()[0]["fit"] == "weak"


async def test_only_refusals_end_the_interview_and_invent_nothing(
    harness: type[GraphHarness],
) -> None:
    sonnet = FakeLLM(make_plan("s4", "s5"))
    sonnet.defaults = {AnswerReading: reading("declined", follow_up="Anything similar?")}
    run = harness(FakeLLM(make_job(("SQL", "Power BI"))), sonnet)
    state = await run.send(CVState(session_id="t", path="A", jd_text=JD))

    while state.current_question:  # each reply is a refusal of one word
        state = await run.answer("skip" if state.questions_asked % 2 else "no")

    assert await run.waiting_in() == ("review_profile",)
    assert state.questions_asked <= settings.max_interview_questions
    assert {slot.status for slot in state.slots} == {"declined"}
    assert state.profile.facts == []


class ApprovingLLM(FakeLLM):
    """Approves every claim, so a test need not know which bullets survive the limits."""

    def _next_answer(self, schema, prompt, inputs):  # noqa: ANN001, ANN202
        """Judge the claims that were really sent."""
        if schema is Judgements:
            ids = re.findall(r'"id": "(c\d+)"', "\n".join(inputs.values()))
            return judge(**dict.fromkeys(ids, "supported"))
        return super()._next_answer(schema, prompt, inputs)


def read_long_cv(text: str) -> ExtractedCV:
    """List every job and bullet of the six-page CV, as the Analyst would."""
    facts: list[ExtractedFact] = []
    entry = 0
    for number, line in enumerate((line for line in text.splitlines() if line.strip()), start=1):
        header = re.fullmatch(r"(.+), (.+), (\d{4} - (?:\d{4}|Present))", line.strip())
        if header:
            entry += 1
            for kind, value in zip(("title", "employer", "date"), header.groups(), strict=True):
                facts.append(cv_fact(kind, value, number, f"exp{entry}"))
        elif entry and line.strip().startswith("\u2022"):
            facts.append(cv_fact("achievement", "", number, f"exp{entry}"))
    return ExtractedCV(contact=NO_CONTACT, facts=facts)


async def test_six_pages_become_at_most_two(harness: type[GraphHarness]) -> None:
    data = (FILES / "long_six_pages.pdf").read_bytes()
    text = (await extract_text("cv.pdf", data, FakeLLM())).text
    haiku = HaikuBySchema(make_job(), read_long_cv(text), make_gaps(others=("r1",)))
    run = harness(haiku, ApprovingLLM())
    state = await run.send(CVState(session_id="t", path="B", jd_text=JD, cv_text=text))
    # A Writer that ignores the limits twice: every bullet of the old CV, word for word.
    bullets: dict[str, list[Claim]] = {}
    for fact in state.profile.facts:
        if fact.type == "achievement":
            copied = claim(f"c{fact.id[1:]}", fact.value, fact.id)
            bullets.setdefault(fact.entry_id, []).append(copied)
    assert sum(len(claims) for claims in bullets.values()) > 100
    draft = make_draft(
        entries=[DraftEntry(entry_id=e, bullets=claims) for e, claims in bullets.items()]
    )
    run.sonnet._answers += [draft, draft]

    done = await run.answer(state.profile.model_dump())

    kept = [len(job.bullets) for job in done.document.experience]
    assert max(kept) <= settings.max_bullets_per_entry
    assert sum(kept) == settings.max_bullets_total
    # Shorter, but no job disappeared.
    assert len(kept) == len(state.profile.entry_ids())
    with pymupdf.open(stream=data) as before:
        assert before.page_count == 6
    with pymupdf.open(stream=render_pdf(done.document, "classic")) as after:
        assert after.page_count <= 2


def test_graduate_without_a_job_gets_no_empty_heading() -> None:
    profile = CandidateProfile(
        contact=NO_CONTACT.model_copy(update={"full_name": "Ada Test"}),
        facts=[
            make_fact(1, "degree", "BSc Statistics", "edu1"),
            make_fact(2, "institution", "Example University", "edu1"),
            make_fact(3, "tool", "SQL"),
        ],
    )
    draft = make_draft(skills=[claim("c1", "SQL", "f3")])
    document = build_document(profile, draft)

    word = docx.Document(io.BytesIO(render_docx(document, "classic")))

    for text in (
        text_of(render_pdf(document, "classic")),
        "\n".join(paragraph.text for paragraph in word.paragraphs),
    ):
        assert "BSc Statistics" in text
        for empty in ("Experience", "Projects", "Summary", "Certifications"):
            assert empty not in text


class EchoLLM(FakeLLM):
    """An Interviewer that stores each user's own words, however the turns are mixed.

    A normal script hands out answers in order, so parallel users would get each
    other's. The barrier opens only when all answers are being read at the same time.
    """

    def __init__(self, users: int) -> None:
        """Wait for this many simultaneous answers."""
        super().__init__()
        self._all_here = asyncio.Barrier(users)

    async def structured(self, schema, prompt, inputs, images=(), check=None):  # noqa: ANN001, ANN201
        """Return "I know X" as the tool X."""
        if schema is QuestionPlan:
            return make_plan("s4")
        async with asyncio.timeout(60):
            await self._all_here.wait()
        words = inputs[USER_ANSWER]
        return reading("answered", tool(words.removeprefix("I know "), words))


async def test_three_users_at_once_never_mix(
    api: httpx.AsyncClient, use_models: UseModels, make_user: MakeUser
) -> None:
    tools = ["Tableau", "Excel", "Looker"]
    users = [await make_user(f"{name.lower()}@example.com") for name in tools]
    haiku = FakeLLM()
    use_models(haiku, EchoLLM(len(tools)))
    haiku.defaults[JobProfile] = make_job()

    started = [r.json() for r in await asyncio.gather(*(start(api, user) for user in users))]
    answered = await asyncio.gather(
        *(
            answer(api, user, state, f"I know {name}")
            for user, state, name in zip(users, started, tools, strict=True)
        )
    )
    states = [response.json() for response in answered]

    assert len({state["id"] for state in states}) == len(tools)
    for state, name in zip(states, tools, strict=True):
        assert [fact["value"] for fact in state["profile"]["facts"]] == [name]
        assert [turn["answer"] for turn in state["history"]] == [f"I know {name}"]
        assert state["question"]["id"] == "q2"
