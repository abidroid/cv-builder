"""Session routes: start, answer, review, generate, cover letter, download, delete.

Every route needs a token. A session of another user answers 404, like one that
does not exist.
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, File, Form, Query, Request, Response, UploadFile

from app.config import settings
from app.deps import CurrentUser, PipelineDep, SessionDep, SessionFactoryDep
from app.schemas.api import (
    AnswerRequest,
    GenerateRequest,
    GenerateResponse,
    LetterStartedResponse,
    ProfileUpdate,
    SessionResponse,
    SessionSummary,
    TemplateName,
    error_responses,
)
from app.security import limiter, user_or_ip
from app.services import session_service
from app.services.session_service import SessionInput, Upload

router = APIRouter(prefix="/sessions", tags=["sessions"])

_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_JD_EXAMPLE = (
    "We are hiring a Data Analyst. You know SQL and Power BI and build reports for our "
    "stores. Tableau is a plus."
)

TemplateQuery = Annotated[
    TemplateName | None,
    Query(description="Look of the file. Default: the one chosen when generating."),
]
_PDF_FILE = {200: {"content": {"application/pdf": {"example": "%PDF-1.4 ..."}}}}
_DOCX_FILE = {200: {"content": {_DOCX: {"example": "(binary Word file)"}}}}


async def _read_upload(file: UploadFile | None) -> Upload | None:
    """Read a file into memory, but never more than one byte over the limit."""
    if file is None or not file.filename:
        return None
    return Upload(file.filename, await file.read(settings.max_upload_mb * 1024 * 1024 + 1))


@router.post(
    "",
    summary="Start a session",
    description=(
        "Send the job description **once**: as text, file or link. Path A builds a CV from an "
        "interview; Path B also needs `cv_file` (PDF, DOCX, TXT or MD, up to 5 MB). The answer "
        "comes after the analysis, usually in 5 to 60 seconds, and holds the first question. If "
        "the start fails, nothing is kept."
    ),
    response_model=SessionResponse,
    status_code=201,
    responses=error_responses(400, 401, 413, 415, 422, 429, 503),
)
@limiter.limit(settings.rate_limit_start, key_func=user_or_ip)
async def start_session(
    request: Request,
    user: CurrentUser,
    db: SessionDep,
    pipeline: PipelineDep,
    path: Annotated[Literal["A", "B"], Form(description="A: build. B: optimise a CV.")],
    jd_text: Annotated[
        str | None, Form(description="50 to 15,000 characters.", examples=[_JD_EXAMPLE])
    ] = None,
    jd_url: Annotated[str | None, Form(description="Link to a public job posting.")] = None,
    jd_file: Annotated[UploadFile | None, File(description="PDF, DOCX, TXT or MD.")] = None,
    cv_file: Annotated[UploadFile | None, File(description="Path B: the current CV.")] = None,
) -> SessionResponse:
    """Start a session.

    Args:
        request: Needed by the rate limiter.
        user: The logged-in user.
        db: Database session.
        pipeline: Graph and models.
        path: A or B.
        jd_text: Pasted job description.
        jd_url: Link to it.
        jd_file: Or a file.
        cv_file: The CV (Path B).

    Returns:
        The session with its first question.
    """
    data = SessionInput(
        path, jd_text, jd_url, await _read_upload(jd_file), await _read_upload(cv_file)
    )
    return await session_service.start(db, pipeline, user.id, data)


@router.get(
    "",
    summary="List my sessions",
    description="Your sessions, newest first. Sessions are deleted after 7 days.",
    response_model=list[SessionSummary],
    status_code=200,
    responses=error_responses(401, 503),
)
async def list_sessions(user: CurrentUser, db: SessionDep) -> list[SessionSummary]:
    """List the user's sessions.

    Args:
        user: The logged-in user.
        db: Database session.

    Returns:
        One entry per session.
    """
    return await session_service.list_sessions(db, user.id)


@router.get(
    "/{session_id}",
    summary="Read a session",
    description=(
        "Everything about one session: stage, open question, chat, profile, gap report, "
        "activity log and, when `stage` is `done`, the CV with its reports. Ask again every few "
        "seconds while `stage` is `generating`."
    ),
    response_model=SessionResponse,
    status_code=200,
    responses=error_responses(401, 404, 422, 503),
)
async def get_session(
    session_id: uuid.UUID, user: CurrentUser, db: SessionDep, pipeline: PipelineDep
) -> SessionResponse:
    """Read a session.

    Args:
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        pipeline: Gives access to the saved interview.

    Returns:
        The state.
    """
    return await session_service.get_state(db, pipeline, user.id, session_id)


@router.post(
    "/{session_id}/answers",
    summary="Answer the open question",
    description=(
        "Returns the next question, or `stage: review` when the interview is over. Send `skip` "
        "to move on. After a 503 the question stays open: send the answer again."
    ),
    response_model=SessionResponse,
    status_code=200,
    responses=error_responses(401, 404, 409, 422, 503),
)
async def answer_question(
    session_id: uuid.UUID,
    data: AnswerRequest,
    user: CurrentUser,
    db: SessionDep,
    pipeline: PipelineDep,
) -> SessionResponse:
    """Answer the open question.

    Args:
        session_id: The session.
        data: The answer.
        user: The logged-in user.
        db: Database session.
        pipeline: The graph.

    Returns:
        The state after the answer.
    """
    return await session_service.answer(db, pipeline, user.id, session_id, data)


@router.put(
    "/{session_id}/profile",
    summary="Save the reviewed profile",
    description=(
        "Send the complete profile after editing; a fact that is missing is deleted. New and "
        "changed facts get the source `profile_review`. Possible after the interview. A CV that "
        "was already generated is removed, because it would no longer match."
    ),
    response_model=SessionResponse,
    status_code=200,
    responses=error_responses(401, 404, 409, 422, 503),
)
async def update_profile(
    session_id: uuid.UUID,
    data: ProfileUpdate,
    user: CurrentUser,
    db: SessionDep,
    pipeline: PipelineDep,
) -> SessionResponse:
    """Save the reviewed profile.

    Args:
        session_id: The session.
        data: The complete profile.
        user: The logged-in user.
        db: Database session.
        pipeline: Gives access to the original CV's facts.

    Returns:
        The state with the saved profile.
    """
    return await session_service.update_profile(db, pipeline, user.id, session_id, data)


@router.post(
    "/{session_id}/generate",
    summary="Generate the CV",
    description=(
        "Starts writing and fact-checking in the background and answers at once with 202. Read "
        "the session every few seconds until `stage` is `done` or `failed`; after `failed` you "
        "can call this again."
    ),
    response_model=GenerateResponse,
    status_code=202,
    responses=error_responses(401, 404, 409, 422, 429, 503),
)
@limiter.limit(settings.rate_limit_generate, key_func=user_or_ip)
async def generate(
    request: Request,
    session_id: uuid.UUID,
    data: GenerateRequest,
    user: CurrentUser,
    db: SessionDep,
    sessions: SessionFactoryDep,
    pipeline: PipelineDep,
    background: BackgroundTasks,
) -> GenerateResponse:
    """Start generating the CV.

    Args:
        request: Needed by the rate limiter.
        session_id: The session.
        data: The chosen template.
        user: The logged-in user.
        db: Database session.
        sessions: For the background task, which outlives this request.
        pipeline: The graph.
        background: Runs the work after the response was sent.

    Returns:
        The session id and its new stage.
    """
    await session_service.claim_generation(db, user.id, session_id, data.template)
    background.add_task(session_service.run_generation, sessions, pipeline, session_id)
    return GenerateResponse(id=session_id, stage="generating")


@router.get(
    "/{session_id}/cv.pdf",
    summary="Download the CV as PDF",
    description="The finished CV. The file is made on request and never stored.",
    response_class=Response,
    status_code=200,
    responses={**_PDF_FILE, **error_responses(401, 404, 409, 422, 503)},
)
async def download_pdf(
    session_id: uuid.UUID, user: CurrentUser, db: SessionDep, template: TemplateQuery = None
) -> Response:
    """Download the CV as PDF.

    Args:
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        template: The look of the file.

    Returns:
        The file.
    """
    data = await session_service.render_file(db, user.id, session_id, "cv", "pdf", template)
    return _file_response(data, "application/pdf", "cv.pdf")


@router.get(
    "/{session_id}/cv.docx",
    summary="Download the CV as DOCX",
    description="The same content as the PDF, for editing in Word.",
    response_class=Response,
    status_code=200,
    responses={**_DOCX_FILE, **error_responses(401, 404, 409, 422, 503)},
)
async def download_docx(
    session_id: uuid.UUID, user: CurrentUser, db: SessionDep, template: TemplateQuery = None
) -> Response:
    """Download the CV as DOCX.

    Args:
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        template: The look of the file.

    Returns:
        The file.
    """
    data = await session_service.render_file(db, user.id, session_id, "cv", "docx", template)
    return _file_response(data, _DOCX, "cv.docx")


@router.post(
    "/{session_id}/cover-letter",
    summary="Write a cover letter",
    description=(
        "Writes a letter for the same job from the same confirmed facts, checked by the same "
        "Fact-Checker. Possible when `stage` is `done`; answers at once with 202. Read the "
        "session until `letter.status` is `done` or `failed`. The CV stays available. Calling it "
        "again replaces the letter."
    ),
    response_model=LetterStartedResponse,
    status_code=202,
    responses=error_responses(401, 404, 409, 422, 429, 503),
)
@limiter.limit(settings.rate_limit_generate, key_func=user_or_ip)
async def write_cover_letter(
    request: Request,
    session_id: uuid.UUID,
    user: CurrentUser,
    db: SessionDep,
    sessions: SessionFactoryDep,
    pipeline: PipelineDep,
    background: BackgroundTasks,
) -> LetterStartedResponse:
    """Start writing the cover letter.

    Args:
        request: Needed by the rate limiter.
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        sessions: For the background task, which outlives this request.
        pipeline: The graph.
        background: Runs the work after the response was sent.

    Returns:
        The session id and the letter's status.
    """
    await session_service.claim_letter(db, user.id, session_id)
    background.add_task(session_service.run_letter, sessions, pipeline, session_id)
    return LetterStartedResponse(id=session_id, letter_status="writing")


@router.get(
    "/{session_id}/cover-letter.pdf",
    summary="Download the cover letter as PDF",
    description="The finished letter, in the same look as the CV.",
    response_class=Response,
    status_code=200,
    responses={**_PDF_FILE, **error_responses(401, 404, 409, 422, 503)},
)
async def download_letter_pdf(
    session_id: uuid.UUID, user: CurrentUser, db: SessionDep, template: TemplateQuery = None
) -> Response:
    """Download the cover letter as PDF.

    Args:
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        template: The look of the file.

    Returns:
        The file.
    """
    data = await session_service.render_file(db, user.id, session_id, "letter", "pdf", template)
    return _file_response(data, "application/pdf", "cover-letter.pdf")


@router.get(
    "/{session_id}/cover-letter.docx",
    summary="Download the cover letter as DOCX",
    description="The same content as the PDF, for editing in Word.",
    response_class=Response,
    status_code=200,
    responses={**_DOCX_FILE, **error_responses(401, 404, 409, 422, 503)},
)
async def download_letter_docx(
    session_id: uuid.UUID, user: CurrentUser, db: SessionDep, template: TemplateQuery = None
) -> Response:
    """Download the cover letter as DOCX.

    Args:
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        template: The look of the file.

    Returns:
        The file.
    """
    data = await session_service.render_file(db, user.id, session_id, "letter", "docx", template)
    return _file_response(data, _DOCX, "cover-letter.docx")


def _file_response(data: bytes, media_type: str, filename: str) -> Response:
    """Send a file as a download that no browser or proxy keeps a copy of."""
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    }
    return Response(data, media_type=media_type, headers=headers)


@router.delete(
    "/{session_id}",
    summary="Delete a session",
    description="Deletes the interview, the profile, the CV and the activity log for good.",
    status_code=204,
    responses=error_responses(401, 404, 422, 503),
)
async def delete_session(
    session_id: uuid.UUID, user: CurrentUser, db: SessionDep, pipeline: PipelineDep
) -> None:
    """Delete a session.

    Args:
        session_id: The session.
        user: The logged-in user.
        db: Database session.
        pipeline: Knows where the interview is saved.
    """
    await session_service.delete_session(db, pipeline, user.id, session_id)
