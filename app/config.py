"""Application settings: every constant, limit, model name and secret lives here.

Values come from environment variables or the `.env` file (pydantic-settings).
Other modules import `settings` and never read `os.environ` directly, so a
limit such as the 12-question interview cap is changed in exactly one place.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class Settings(BaseSettings):
    """Typed configuration for the whole application.

    Field names map to upper-case environment variables (``database_url`` reads
    ``DATABASE_URL``). Secrets use ``SecretStr`` so they print as ``**********``
    in logs, tracebacks and screen recordings.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # "KEY=" counts as unset, so a blank required secret fails at startup
        # with "missing" instead of a confusing connection error later.
        env_ignore_empty=True,
        # Unknown keys in .env must not crash startup.
        extra="ignore",
    )

    # --- App ----------------------------------------------------------------
    app_env: Literal["development", "test", "production"] = "development"
    # Shown by /health and Swagger, so a deploy can be matched to its code.
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    # NoDecode: read the raw string and split it ourselves (see the validator),
    # because pydantic-settings would otherwise expect a JSON list in .env.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    # --- LLMs ---------------------------------------------------------------
    anthropic_api_key: SecretStr
    model_sonnet: str = "claude-sonnet-5-5"
    model_haiku: str = "claude-haiku-5-5"
    # How much a model thinks before answering. These models reject a temperature,
    # so effort is the setting that trades quality for cost and speed.
    effort_sonnet: Effort = "medium"
    effort_haiku: Effort = "low"
    # Room for thinking plus the longest answer: listing the facts of a six-page CV
    # took up to 14,400 tokens. Only tokens really used are paid for.
    llm_max_output_tokens: int = 24_000
    # Only the evaluation judge uses OpenAI, so the API runs without it.
    openai_api_key: SecretStr | None = None
    judge_model: str = "gpt-6.1-terra"
    # Float so a tiny value can demonstrate the 503 path in a test or demo.
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 2

    # --- Database (Neon) ----------------------------------------------------
    database_url: SecretStr
    # Optional for the app; tests that need Neon skip themselves without it.
    test_database_url: SecretStr | None = None
    # Attempts to reach Neon per request before answering 503 (Neon may be
    # waking from suspend, which takes a second or two).
    db_max_retries: int = 3
    # A health check must answer quickly, so the database probe gets a short timeout.
    health_timeout_s: float = 3.0

    # --- Auth ---------------------------------------------------------------
    jwt_secret: SecretStr
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # --- Limits (reasons in DESIGN.md) --------------------------------------
    max_interview_questions: int = 12
    max_followups_per_slot: int = 2
    max_offtopic_in_a_row: int = 3
    max_rewrites: int = 2
    # Together these keep a CV within two pages (proven in tests/test_rendering.py).
    max_bullets_per_entry: int = 6
    max_bullets_total: int = 20
    # The model's part of a cover letter; with the fixed parts it stays on one page.
    max_letter_sentences: int = 8
    max_letter_requirements: int = 3
    max_upload_mb: int = 5
    # A DOCX is a zip: refuse one that would unpack to far more than it weighs.
    max_docx_unpacked_mb: int = 50
    # Each scanned page is one paid vision call; a real CV is under 10 pages.
    max_scanned_pages: int = 10
    # Sharp enough to read 9 pt text, about 1 MB per A4 page image.
    scan_dpi: int = 150
    # A page with fewer characters than this has no usable text layer.
    min_page_chars: int = 50
    # Longest passage one fact may cite as proof. Without a limit, "the whole CV"
    # would prove any combination of words in it.
    max_quote_lines: int = 5
    jd_min_chars: int = 50
    jd_max_chars: int = 15_000
    jd_url_timeout_s: float = 10.0
    jd_url_max_mb: int = 2
    jd_url_max_redirects: int = 3
    answer_max_chars: int = 2_000
    # All facts and contact details together; a six-page CV has about 20,000.
    profile_max_chars: int = 60_000
    # Writing and checking takes about a minute. After this time it is stopped, and a
    # session still marked "generating" (server restarted) may be generated again.
    generation_timeout_s: float = 300.0
    session_ttl_days: int = 7
    cleanup_interval_hours: int = 24
    rate_limit_login: str = "5/minute"
    rate_limit_signup: str = "10/hour"
    # Starting a session costs several model calls, so it is limited like generate.
    rate_limit_start: str = "10/hour"
    rate_limit_generate: str = "10/hour"

    # --- Monitoring (Langfuse Cloud) ----------------------------------------
    # Optional: without keys, tracing is simply off (tests, fresh clones).
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        """Turn ``"https://a.com, https://b.com"`` into a list of origins.

        Args:
            value: The raw value from the environment or a default list.

        Returns:
            A list of trimmed, non-empty origins, or the value unchanged if it
            is already a list.
        """
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Build the settings once and reuse the same object afterwards.

    Returns:
        The cached `Settings` instance.

    Raises:
        RuntimeError: If a setting is missing or invalid. Only field names are
            reported, because pydantic's own message echoes the raw input
            values, which would print real secrets on screen.
    """
    try:
        return Settings()  # type: ignore[call-arg]  # required fields come from .env
    except ValidationError as exc:
        fields = ", ".join(".".join(map(str, err["loc"])).upper() for err in exc.errors())
        raise RuntimeError(f"Invalid or missing settings in .env: {fields}") from None


settings = get_settings()
