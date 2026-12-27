"""The Interviewer agent: finds out what the CV still needs, one question at a time.

Two steps use Claude Sonnet: `write_questions` (once, when the interview is
planned) and `read_answer` (once per answer). Everything that must be exact is
plain code: which topics there are (`plan_slots`), whether a fact is proven, and
what happens next (`next_step`), including every limit.
"""

import logging

from app.agents.prompt_loader import USER_ANSWER, facts_for_prompt, load_prompt
from app.config import settings
from app.exceptions import LLMOutputError
from app.llm import StructuredLLM
from app.schemas.gap import GapReport
from app.schemas.interview import (
    AnsweredFact,
    AnswerReading,
    Exchange,
    Question,
    QuestionKind,
    QuestionPlan,
    Slot,
)
from app.schemas.job import JobProfile, Requirement
from app.schemas.profile import CandidateProfile, Fact
from app.schemas.state import CVState
from app.truth import contains_verbatim, normalise

logger = logging.getLogger(__name__)

# Fixed wording: these questions are the same for every job, so a model call
# would only add cost. Each pair is (topic, question).
_BASICS = [
    (
        "Current or most recent job",
        "What is your current or most recent job? Please give your job title, the employer, "
        "when you started (and ended), and your main tasks.",
    ),
    (
        "Earlier jobs",
        "What did you do before that? Please list earlier jobs, internships, volunteering or "
        "larger projects, each with the employer, your title, the dates and what you did.",
    ),
    (
        "Education",
        "What did you study? Please give the degree or certificate, the school or university, "
        "and the years.",
    ),
]
_GENERAL_SKILLS = (
    "Main skills and tools",
    "Which skills and tools do you use most in your work, and what do you use them for?",
)
_ACHIEVEMENT = (
    "A result you are proud of",
    "Which result from your work or studies are you most proud of? If you measured it, "
    "please give the number; if not, just describe it.",
)

_REDIRECT = 'Let\'s stay with your CV. You can answer the question below, or type "skip".'


def plan_slots(job: JobProfile, gap_report: GapReport | None) -> list[Slot]:
    """List the topics to cover, in the order they will be asked.

    Args:
        job: What the employer asks for, most important first.
        gap_report: Path B only. None means Path A, where nothing is known yet.

    Returns:
        Path A: basics, must-haves, nice-to-haves, one achievement. Path B: only
        the gaps the Analyst marked as plausible, so the user is not asked about
        what the CV already shows.
    """
    if gap_report is not None:
        plausible = {item.requirement_id for item in gap_report.items if item.plausible}
        must_have = [r for r in job.must_have if r.id in plausible]
        nice_to_have = [r for r in job.nice_to_have if r.id in plausible]
        return _number([*_required(must_have), *_optional(nice_to_have)])

    # A job that names no requirements would otherwise leave the skills section empty.
    basics = _BASICS if job.must_have else [*_BASICS, _GENERAL_SKILLS]
    return _number(
        [
            *(
                Slot(id="-", topic=topic, priority="basic", requirement_id=None, question=question)
                for topic, question in basics
            ),
            *_required(job.must_have),
            *_optional(job.nice_to_have),
            Slot(
                id="-",
                topic=_ACHIEVEMENT[0],
                priority="achievement",
                requirement_id=None,
                question=_ACHIEVEMENT[1],
            ),
        ]
    )


def _required(requirements: list[Requirement]) -> list[Slot]:
    """Make one slot per must-have requirement."""
    return [
        Slot(id="-", topic=r.text, priority="must_have", requirement_id=r.id) for r in requirements
    ]


def _optional(requirements: list[Requirement]) -> list[Slot]:
    """Make one slot per nice-to-have requirement."""
    return [
        Slot(id="-", topic=r.text, priority="nice_to_have", requirement_id=r.id)
        for r in requirements
    ]


def _number(slots: list[Slot]) -> list[Slot]:
    """Give the slots their final ids, ``s1``, ``s2``, ..., in asking order."""
    return [slot.model_copy(update={"id": f"s{n}"}) for n, slot in enumerate(slots, start=1)]


async def write_questions(
    slots: list[Slot], job: JobProfile, profile: CandidateProfile, llm: StructuredLLM
) -> list[Slot]:
    """Write the opening question of every slot that has none yet.

    All questions come from one call, so a turn later needs only one call (to
    read the answer) and the user waits half as long.

    Args:
        slots: Result of `plan_slots`.
        job: Used for the job title.
        profile: What the CV already says (empty in Path A).
        llm: The Interviewer's model (Sonnet).

    Returns:
        The same slots, each with a question.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If a question is still missing after the retry (503).
    """
    open_ids = [slot.id for slot in slots if not slot.question]
    if not open_ids:
        return slots

    def check(plan: QuestionPlan) -> list[str]:
        if sorted(item.slot_id for item in plan.questions) == sorted(open_ids):
            return []
        return [f"Write exactly one question for each of these ids: {', '.join(open_ids)}."]

    inputs = {
        "role": job.role,
        "topics": _topics_for_prompt([slot for slot in slots if not slot.question]),
        "known_facts": facts_for_prompt(profile),
    }
    plan = await llm.structured(
        QuestionPlan, load_prompt("interviewer_questions"), inputs, check=check
    )
    if check(plan):
        raise LLMOutputError()
    written = {item.slot_id: item.question for item in plan.questions}
    return [
        slot.model_copy(update={"question": slot.question or written[slot.id]}) for slot in slots
    ]


def _topics_for_prompt(slots: list[Slot]) -> str:
    """List slots as ``s4: Experience with Power BI``, one per line."""
    return "\n".join(f"{slot.id}: {slot.topic}" for slot in slots)


async def read_answer(state: CVState, llm: StructuredLLM) -> AnswerReading:
    """Find out what the user's last answer says.

    Args:
        state: The session; ``last_answer`` replies to ``current_question``.
        llm: The Interviewer's model (Sonnet).

    Returns:
        The outcome and the facts that are proven by the user's own words.
        Unproven facts are sent back once, then dropped.

    Raises:
        UpstreamUnavailableError: If the model cannot be reached (503).
        LLMOutputError: If the model gives no usable answer (503).
    """
    answer = state.last_answer
    if is_skip(answer):
        # No model needed, and no related question: the user wants to move on.
        return AnswerReading(
            outcome="declined", facts=[], covered_slot_ids=[], denied_slot_ids=[], follow_up=""
        )

    question, profile = _question(state), _profile(state)
    other_slots = [s for s in state.slots if s.status == "open" and s.id != question.slot_id]
    inputs = {
        "question": question.text,
        "topic": _slot(state, question.slot_id).topic,
        "open_topics": _topics_for_prompt(other_slots),
        "known_facts": facts_for_prompt(profile),
        USER_ANSWER: answer,
    }
    reading = await llm.structured(
        AnswerReading,
        load_prompt("interviewer_answer"),
        inputs,
        check=lambda r: _find_problems(r, question, answer, profile),
    )
    proven = [f for f in reading.facts if _is_proven(f, reading.outcome, question, answer)]
    if len(proven) < len(reading.facts):
        # The number only: the facts themselves are private.
        logger.warning("Dropped %d unproven interview facts", len(reading.facts) - len(proven))
    return reading.model_copy(update={"facts": proven})


def is_skip(answer: str) -> bool:
    """Tell whether the user typed (or clicked) "skip" and nothing else."""
    return normalise(answer).strip(".! ") == "skip"


def _is_proven(fact: AnsweredFact, outcome: str, question: Question, answer: str) -> bool:
    """Check that the user really said this.

    Args:
        fact: The model's report.
        outcome: The model's verdict on the whole answer.
        question: The question that was asked.
        answer: The user's exact words.

    Returns:
        True if the quote stands in the answer and the value stands in the quote,
        or in a question that the user confirmed. After "I don't have it", a value
        named by the question is exactly what the user does not have.
    """
    if outcome == "off_topic" or not contains_verbatim(answer, fact.quote):
        return False
    value = fact.value.strip() or fact.quote
    named_in_question = contains_verbatim(question.text, value)
    if outcome == "declined" and named_in_question:
        return False
    return named_in_question or contains_verbatim(fact.quote, value)


def _find_problems(
    reading: AnswerReading, question: Question, answer: str, profile: CandidateProfile
) -> list[str]:
    """Describe what is wrong with a reading, so the model can correct it.

    Args:
        reading: The model's answer.
        question: The question that was asked.
        answer: The user's exact words.
        profile: The facts known before this answer.

    Returns:
        One sentence per problem; empty if everything is fine.
    """
    problems = [
        f"{fact.type} '{fact.value}' is not proven: copy the quote exactly from the answer and "
        "the value exactly from the quote, and leave out what the candidate does not have."
        for fact in reading.facts
        if not _is_proven(fact, reading.outcome, question, answer)
    ]
    if reading.outcome == "answered" and not reading.facts:
        problems.append("An answered question has at least one fact; list what the answer states.")
    if reading.outcome == "vague" and not reading.follow_up.strip():
        problems.append("A vague answer needs a follow_up question.")

    # Two employers under one id would put one job's achievements under the other.
    employers = {f.entry_id: f.value for f in profile.facts if f.type == "employer" and f.entry_id}
    for fact in reading.facts:
        if fact.type != "employer":
            continue
        if fact.entry_id is None:
            problems.append(f"Employer '{fact.value}' needs an entry_id.")
        elif normalise(employers.setdefault(fact.entry_id, fact.value)) != normalise(fact.value):
            problems.append(
                f"{fact.entry_id} already belongs to '{employers[fact.entry_id]}'; "
                f"use another entry_id for '{fact.value}' and its facts."
            )
    return problems


def next_step(state: CVState, reading: AnswerReading) -> CVState:
    """Apply the interview rules to one answer. No model call, so fully testable.

    Args:
        state: The session with the answered question.
        reading: Result of `read_answer`.

    Returns:
        A copy of the state with the new facts, updated slots and either the next
        question or none, which means the interview is over.
    """
    question, profile = _question(state), _profile(state)
    history = [*state.history, Exchange(question=question, answer=state.last_answer)]
    if reading.outcome == "off_topic":
        return _redirect(state.model_copy(update={"history": history}))

    slot = _slot(state, question.slot_id)
    had_facts = _has_facts(state, slot.id)
    follow_up_kind = _follow_up_kind(state, reading, had_facts)

    if follow_up_kind == "follow_up":
        status = "open"
    elif question.kind == "related":
        status = "declined"  # similar experience does not fill the original topic
    elif reading.outcome == "declined":
        status = "filled" if had_facts else "declined"
    else:
        status = "filled" if had_facts or reading.facts else "declined"

    covered = set(reading.covered_slot_ids) if reading.facts else set()
    slots = []
    for other in state.slots:
        if other.id == slot.id:
            followups = slot.followups + (1 if follow_up_kind else 0)
            other = other.model_copy(update={"status": status, "followups": followups})
        elif other.id in covered and other.status == "open":
            other = other.model_copy(update={"status": "filled"})
        elif (
            other.id in reading.denied_slot_ids and other.status == "open" and other.requirement_id
        ):
            # Only job requirements: jobs and education are always worth asking about.
            other = other.model_copy(update={"status": "declined"})
        slots.append(other)

    updated = state.model_copy(
        update={
            "history": history,
            "slots": slots,
            "offtopic_in_a_row": 0,
            "profile": _add_facts(profile, reading.facts, question.id),
        }
    )
    if follow_up_kind:
        return _ask(updated, slot.id, reading.follow_up.strip(), follow_up_kind)
    return ask_next_slot(updated)


def ask_next_slot(state: CVState) -> CVState:
    """Open the next topic, or end the interview.

    Args:
        state: The session.

    Returns:
        A copy with the next question, or with none if no slot is open or the
        question limit is reached.
    """
    slot = next((slot for slot in state.slots if slot.status == "open"), None)
    if slot is None or _limit_reached(state):
        return state.model_copy(update={"current_question": None})
    return _ask(state, slot.id, slot.question, "opening")


def _limit_reached(state: CVState) -> bool:
    """Tell whether all allowed questions were asked."""
    return state.questions_asked >= settings.max_interview_questions


def _ask(state: CVState, slot_id: str, text: str, kind: QuestionKind) -> CVState:
    """Put a new question into the state and count it."""
    number = state.questions_asked + 1
    question = Question(id=f"q{number}", slot_id=slot_id, text=text, kind=kind)
    return state.model_copy(update={"current_question": question, "questions_asked": number})


def _redirect(state: CVState) -> CVState:
    """Handle an off-topic message: same question again, or the end after three.

    The repeated question keeps its id and is not counted, so chatting does not
    use up the user's questions. The reply is fixed text: nothing the user wrote
    can influence it.
    """
    in_a_row = state.offtopic_in_a_row + 1
    ended = in_a_row >= settings.max_offtopic_in_a_row
    repeated = _question(state).model_copy(update={"notice": _REDIRECT})
    return state.model_copy(
        update={
            "offtopic_in_a_row": in_a_row,
            "current_question": None if ended else repeated,
        }
    )


def _follow_up_kind(state: CVState, reading: AnswerReading, had_facts: bool) -> QuestionKind | None:
    """Decide whether to stay on this topic for one more question.

    Args:
        state: The session with the answered question.
        reading: What the answer said.
        had_facts: Whether earlier answers already gave facts for this slot.

    Returns:
        ``follow_up`` after a vague answer, ``related`` after "I don't have it" on
        a must-have, or None to move on.
    """
    question = _question(state)
    slot = _slot(state, question.slot_id)
    if (
        not reading.follow_up.strip()
        or question.kind == "related"
        or slot.followups >= settings.max_followups_per_slot
        or _limit_reached(state)
    ):
        return None
    if reading.outcome == "vague":
        # Someone who only repeats themselves has nothing to add; a third try would annoy them.
        repeated = question.kind == "follow_up" and not _has_news(state, reading)
        return None if repeated else "follow_up"
    # If the answer already named something similar, there is nothing left to ask.
    nothing_known = not had_facts and not reading.facts
    if reading.outcome == "declined" and slot.priority == "must_have" and nothing_known:
        return "related"
    return None


def _has_news(state: CVState, reading: AnswerReading) -> bool:
    """Tell whether an answer gave at least one fact that was not known yet."""
    before = _profile(state)
    return len(_add_facts(before, reading.facts, "").facts) > len(before.facts)


def tasks_of_another_job(
    profile: CandidateProfile, facts: list[AnsweredFact]
) -> list[AnsweredFact]:
    """Find tasks that an earlier answer already gave for a different job.

    People repeat themselves: asked about an earlier job, they describe the current
    one again. The quote is real, so the proof check passes, but the task would
    stand under a job where it was never done. Only earlier answers count: "at
    both jobs I trained new staff" in one answer is a statement about both.

    Args:
        profile: The facts known before this answer.
        facts: Proven facts from this answer.

    Returns:
        The facts that must not be stored.
    """
    jobs: dict[str, set[str]] = {}
    for known in profile.facts:
        if known.type == "achievement" and known.entry_id:
            jobs.setdefault(_same_task(known.value), set()).add(known.entry_id)
    return [
        fact
        for fact in facts
        if fact.type == "achievement"
        and fact.entry_id
        and fact.entry_id
        not in jobs.get(_same_task(fact.value.strip() or fact.quote), {fact.entry_id})
    ]


def _same_task(text: str) -> str:
    """Return the form in which two descriptions of a task are compared."""
    return normalise(text).rstrip(". ")


def _add_facts(
    profile: CandidateProfile, facts: list[AnsweredFact], question_id: str
) -> CandidateProfile:
    """Store proven facts, skipping known ones and tasks that belong to another job.

    Args:
        profile: The facts known so far.
        facts: Proven facts from one answer.
        question_id: Becomes the source of each fact.

    Returns:
        A new profile. Ids continue after the highest existing number.
    """
    stored = list(profile.facts)
    known = {(f.type, normalise(f.value), f.entry_id) for f in stored}
    number = max((int(f.id[1:]) for f in stored if f.id[1:].isdigit()), default=0)
    misplaced = tasks_of_another_job(profile, facts)
    for fact in facts:
        if fact in misplaced:
            continue
        value = fact.value.strip() or fact.quote.strip()
        key = (fact.type, normalise(value), fact.entry_id)
        if key in known:
            continue
        known.add(key)
        number += 1
        stored.append(
            Fact(
                id=f"f{number}",
                type=fact.type,
                value=value,
                entry_id=fact.entry_id,
                source="interview",
                source_ref=question_id,
                quote=fact.quote,
            )
        )
    return CandidateProfile(contact=profile.contact, facts=stored)


def _has_facts(state: CVState, slot_id: str) -> bool:
    """Tell whether earlier answers about this slot gave at least one fact."""
    question_ids = {e.question.id for e in state.history if e.question.slot_id == slot_id}
    return any(
        fact.source == "interview" and fact.source_ref in question_ids
        for fact in _profile(state).facts
    )


def _question(state: CVState) -> Question:
    """Return the current question; the graph only gets here when there is one."""
    assert state.current_question is not None
    return state.current_question


def _profile(state: CVState) -> CandidateProfile:
    """Return the profile; planning creates it before the first question."""
    assert state.profile is not None
    return state.profile


def _slot(state: CVState, slot_id: str) -> Slot:
    """Find a slot by id."""
    return next(slot for slot in state.slots if slot.id == slot_id)
