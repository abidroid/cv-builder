"""Domain exceptions raised by services and lower layers.

Services never import FastAPI's ``HTTPException``; they raise one of these and
the single handler in `app.main` turns it into the standard error body
``{"error": {"code", "message", "request_id"}}``. Each class declares its own
HTTP status, so the mapping lives next to the error, not inside the services.
"""


class DomainError(Exception):
    """Base class for every expected, user-facing error.

    Attributes:
        status_code: HTTP status the API returns for this error.
        code: Stable machine-readable name the frontend can switch on.
        message: Human-readable explanation, safe to show to the user.
        headers: Extra response headers, e.g. ``WWW-Authenticate`` on 401.
    """

    status_code: int = 500
    code: str = "internal_error"
    default_message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None, headers: dict[str, str] | None = None) -> None:
        """Create the error with an optional custom message and headers.

        Args:
            message: Overrides the class's default message when given.
            headers: Extra headers to send with the error response.
        """
        self.message = message or self.default_message
        self.headers = headers
        super().__init__(self.message)


class InvalidCredentialsError(DomainError):
    """The login failed, or the token is missing, changed or expired."""

    status_code = 401
    code = "invalid_credentials"
    default_message = "Your login is not valid or has expired. Please log in again."

    def __init__(self, message: str | None = None) -> None:
        """Create the error with the header that HTTP requires on a 401.

        Args:
            message: Overrides the default message when given.
        """
        super().__init__(message, headers={"WWW-Authenticate": "Bearer"})


class EmailTakenError(DomainError):
    """Somebody already signed up with this email."""

    status_code = 409
    code = "email_taken"
    default_message = "An account with this email already exists."


class UpstreamUnavailableError(DomainError):
    """An external service (Anthropic, OpenAI, Neon) still failed after retries."""

    status_code = 503
    code = "upstream_unavailable"
    default_message = "A required service is temporarily unavailable. Please try again."


class LLMOutputError(DomainError):
    """The model refused, was cut off, or gave invalid output twice."""

    # 503, not 500: nothing is wrong with the request, and trying again may work.
    status_code = 503
    code = "llm_output_invalid"
    default_message = "The AI service gave an unusable answer. Please try again."


class SessionNotFoundError(DomainError):
    """No such session, or it belongs to somebody else (which is not revealed)."""

    status_code = 404
    code = "session_not_found"
    default_message = "This session does not exist."


class CVNotReadyError(DomainError):
    """The session exists but no CV has been written yet."""

    status_code = 404
    code = "cv_not_generated"
    default_message = "There is no CV yet. Please generate it first."


class LetterNotReadyError(DomainError):
    """The session exists but no cover letter has been written yet."""

    status_code = 404
    code = "letter_not_generated"
    default_message = "There is no cover letter yet. Please ask for it first."


class InvalidStageError(DomainError):
    """The action is not possible at this point of the session."""

    status_code = 409
    code = "invalid_stage"
    default_message = "This is not possible at this point of the session."


class InvalidInputError(DomainError):
    """The request is complete but its content breaks a rule, e.g. a length limit."""

    status_code = 422
    code = "invalid_input"
    default_message = "The input is not valid."


class UnsupportedFileTypeError(DomainError):
    """The upload is not an accepted type, or its content does not match its name."""

    status_code = 415
    code = "unsupported_file_type"
    default_message = "Unsupported file type. Please upload a PDF, DOCX, TXT or MD file."


class FileTooLargeError(DomainError):
    """The upload is over the size limit."""

    status_code = 413
    code = "file_too_large"
    default_message = "The file is too large."


class NoReadableTextError(DomainError):
    """The file is valid but no text could be read from it."""

    status_code = 400
    code = "no_readable_text"
    default_message = "No readable text found. Please upload a text PDF or DOCX."


class NotAJobDescriptionError(DomainError):
    """The Analyst found that the text is not a job description."""

    status_code = 400
    code = "not_a_job_description"
    default_message = "This text does not look like a job description. Please paste a job posting."


class JobUrlError(DomainError):
    """The job posting could not be read from the given link."""

    status_code = 400
    code = "job_url_unreadable"
    default_message = "Could not read that link. Please paste the job description instead."
