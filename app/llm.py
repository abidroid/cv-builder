"""The only module that talks to a language model.

Agents call ``structured(schema, prompt, inputs)`` and get back a validated
Pydantic object or a domain error, never raw text. `LLMClient` calls Claude (or, for
the evaluation judge only, an OpenAI model); `FakeLLM` has the same interface with
scripted answers, so tests are free, fast and give the same result every time.

Two different retries happen here:
- network errors, overload and rate limits: retried by the Anthropic SDK;
- an answer that breaks our schema, or fails the caller's own check: retried once
  by us, with the error message.
"""

import base64
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import anthropic
from langchain_anthropic import ChatAnthropic
from langchain_core.exceptions import ModelError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, SecretStr

from app.agents.prompt_loader import Prompt, wrap_inputs
from app.config import Effort, settings
from app.exceptions import LLMOutputError, UpstreamUnavailableError

logger = logging.getLogger(__name__)

# The first answer plus one retry that shows the model its validation error.
_MAX_ATTEMPTS = 2
# How Claude and OpenAI say "I finished normally".
_FINISHED = ("end_turn", "stop", "completed")


@dataclass(frozen=True)
class LLMCall:
    """What one model call cost. Holds no prompt or CV text, so it is safe to log.

    Attributes:
        model: Model id.
        prompt: Prompt name and version, e.g. ``analyst_job.v1``.
        tokens_in: Input tokens billed.
        tokens_out: Output tokens billed (including thinking).
        latency_ms: Wall-clock time, including the SDK's own retries.
    """

    model: str
    prompt: str
    tokens_in: int
    tokens_out: int
    latency_ms: float


class StructuredLLM(Protocol):
    """What an agent needs from a model; `LLMClient` and `FakeLLM` both fit.

    Attributes:
        calls: One record per model call, read by the graph node for the
            Agent Activity log.
    """

    calls: list[LLMCall]

    async def structured[T: BaseModel](
        self,
        schema: type[T],
        prompt: Prompt,
        inputs: dict[str, str],
        images: Sequence[bytes] = (),
        check: Callable[[T], list[str]] | None = None,
    ) -> T:
        """Ask the model to fill in ``schema``; see `LLMClient.structured`."""
        ...


def build_messages(
    prompt: Prompt, inputs: dict[str, str], images: Sequence[bytes]
) -> list[BaseMessage]:
    """Separate our instructions (system) from the user's data (human message).

    Args:
        prompt: Instructions for this agent step.
        inputs: Name -> text, wrapped in data tags.
        images: PNG files, placed before the text.

    Returns:
        A system message and a human message.
    """
    content: list[str | dict[str, Any]] = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(image).decode("ascii"),
            },
        }
        for image in images
    ]
    if inputs:
        content.append({"type": "text", "text": wrap_inputs(inputs)})
    return [SystemMessage(prompt.text), HumanMessage(content)]


def is_provider_error(exc: Exception) -> bool:
    """Tell a failed call from a bug in our code.

    OpenAI's errors are recognised by their module, so the API need not import it.
    """
    from_openai = type(exc).__module__.partition(".")[0] == "openai"
    return isinstance(exc, (ModelError, anthropic.APIError)) or from_openai


class LLMClient:
    """Calls one model. Create one per agent step, so `calls` is its log."""

    def __init__(self, chat: BaseChatModel, model: str) -> None:
        """Wrap a chat model.

        Args:
            chat: A configured LangChain model (tests pass a stub).
            model: Its id, for the call log.
        """
        self._chat = chat
        self._model = model
        self.calls: list[LLMCall] = []

    async def structured[T: BaseModel](
        self,
        schema: type[T],
        prompt: Prompt,
        inputs: dict[str, str],
        images: Sequence[bytes] = (),
        check: Callable[[T], list[str]] | None = None,
    ) -> T:
        """Get a validated object from the model.

        Args:
            schema: The Pydantic model to fill in.
            prompt: Instructions for this agent step.
            inputs: Name -> user text; wrapped in data tags automatically.
            images: PNG files (scanned CV pages).
            check: Finds problems Pydantic cannot see, e.g. a value that is not
                in the CV. Problems trigger the same single retry.

        Returns:
            A valid instance of ``schema``. After the retry it may still fail
            ``check``: only the caller knows whether to drop a part or give up.

        Raises:
            LLMOutputError: If the model refused, was cut off, or gave invalid
                output twice (503).
            UpstreamUnavailableError: If the provider could not be reached (503).
        """
        # json_schema, not LangChain's default (a forced tool call): Sonnet 5.5
        # cannot be forced to call a tool. include_raw gives us the token usage
        # and returns parsing errors instead of raising them.
        #
        # The copy carries the prompt's name: in Langfuse, tokens and cost hang on the
        # model call itself, and without a name every agent's calls look the same.
        chat = self._chat.model_copy(update={"name": prompt.label})
        model = chat.with_structured_output(schema, method="json_schema", include_raw=True)
        messages = build_messages(prompt, inputs, images)

        for attempt in range(1, _MAX_ATTEMPTS + 1):
            result = await self._call(model, messages, prompt)
            # Refused ("refusal") or cut off ("max_tokens"): asking again with a
            # validation error would not help, so stop here.
            details = result["raw"].response_metadata
            stop_reason = (
                details.get("stop_reason") or details.get("finish_reason") or details.get("status")
            )
            if stop_reason not in _FINISHED:
                logger.warning("LLM stopped early: prompt=%s reason=%s", prompt.label, stop_reason)
                raise LLMOutputError()
            if result["parsed"] is None:
                error = str(result["parsing_error"])
            else:
                problems = check(result["parsed"]) if check else []
                if not problems or attempt == _MAX_ATTEMPTS:
                    return result["parsed"]
                error = "\n".join(problems)
            # The error text can quote the CV, so log only that it happened.
            logger.warning("Invalid LLM output: prompt=%s", prompt.label)
            messages = [
                *messages,
                result["raw"],
                HumanMessage(
                    f"Your answer did not pass validation. Fix it and answer again.\n{error}"
                ),
            ]
        raise LLMOutputError()

    async def _call(self, model: Any, messages: list[BaseMessage], prompt: Prompt) -> dict:
        """Make one model call, timing it and recording its tokens.

        Args:
            model: The model bound to a schema.
            messages: The conversation so far.
            prompt: Used for its label only.

        Returns:
            LangChain's dict with ``raw``, ``parsed`` and ``parsing_error``.

        Raises:
            UpstreamUnavailableError: If the call failed after the SDK's retries.
        """
        start = time.perf_counter()
        try:
            # The name of the span in Langfuse: agent step and prompt version.
            result = await model.ainvoke(messages, config={"run_name": prompt.label})
        except Exception as exc:
            if not is_provider_error(exc):
                raise
            # Type only: an API error message can repeat parts of the request.
            logger.error("LLM call failed: prompt=%s error=%s", prompt.label, type(exc).__name__)
            raise UpstreamUnavailableError() from None
        usage = result["raw"].usage_metadata or {}
        self.calls.append(
            LLMCall(
                model=self._model,
                prompt=prompt.label,
                tokens_in=usage.get("input_tokens", 0),
                tokens_out=usage.get("output_tokens", 0),
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
        return result


def create_chat(
    model: str, effort: Effort, api_key: SecretStr | None = None, timeout: float | None = None
) -> ChatAnthropic:
    """Build a Claude chat model with the timeout, retries and limits from the settings.

    No temperature is sent: Sonnet 5.5 and Haiku 5.5 reject any value but the
    default. Effort (how much the model thinks) is the control they offer.

    Args:
        model: Claude model id.
        effort: ``low`` to ``max``; higher is slower and costs more.
        api_key: Overrides the configured key (used by live tests).
        timeout: Overrides the configured seconds (used by the evaluation baseline).

    Returns:
        The LangChain model. Agents use it through `LLMClient`.
    """
    # LangChain documents these argument names but declares others to type checkers.
    return ChatAnthropic(  # type: ignore[call-arg]
        model=model,
        effort=effort,
        max_tokens=settings.llm_max_output_tokens,
        timeout=timeout or settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        api_key=api_key or settings.anthropic_api_key,
    )


def create_llm(model: str, effort: Effort, api_key: SecretStr | None = None) -> LLMClient:
    """Wrap a Claude model as a client with an empty call log; see `create_chat`."""
    return LLMClient(create_chat(model, effort, api_key), model)


def haiku() -> LLMClient:
    """Build the low-cost client, for reading and extracting (Analyst, vision)."""
    return create_llm(settings.model_haiku, settings.effort_haiku)


def sonnet() -> LLMClient:
    """Build the stronger client, for interviewing, writing and checking."""
    return create_llm(settings.model_sonnet, settings.effort_sonnet)


def judge(timeout: float = 180.0) -> LLMClient:
    """Build the evaluation judge: an OpenAI model, so Claude does not grade Claude.

    Args:
        timeout: Seconds. Longer than in the product: one call checks a whole case.

    Returns:
        A client with an empty call log.
    """
    # Imported here, because the API never calls the judge and should not load it.
    from langchain_openai import ChatOpenAI

    chat = ChatOpenAI(
        model=settings.judge_model,
        api_key=settings.openai_api_key,
        timeout=timeout,
        max_retries=settings.llm_max_retries,
    )
    return LLMClient(chat, settings.judge_model)


class FakeLLM:
    """A scripted stand-in for `LLMClient`: returns prepared answers in order.

    Attributes:
        calls: Same as `LLMClient.calls`, with zero tokens.
        received: The inputs of every call, so a test can check what was sent.
        defaults: Answers by type for calls a test does not care about. They are
            used when the next scripted answer has another type, and not recorded.
    """

    def __init__(self, *answers: BaseModel | Exception) -> None:
        """Prepare the script.

        Args:
            *answers: Returned one per call; an exception is raised instead.
        """
        self._answers = list(answers)
        self.calls: list[LLMCall] = []
        self.received: list[dict[str, str]] = []
        self.defaults: dict[type[BaseModel], BaseModel] = {}

    async def structured[T: BaseModel](
        self,
        schema: type[T],
        prompt: Prompt,
        inputs: dict[str, str],
        images: Sequence[bytes] = (),
        check: Callable[[T], list[str]] | None = None,
    ) -> T:
        """Return the next scripted answer.

        Args:
            schema: The type the caller expects.
            prompt: Recorded by its label.
            inputs: Recorded in `received`.
            images: Ignored.
            check: Applied like the real client does: an answer with problems
                is skipped once and the next scripted answer is used.

        Returns:
            The next answer.

        Raises:
            AssertionError: If the script ran out or holds the wrong type,
                which means the test itself is wrong.
        """
        answer = self._next_answer(schema, prompt, inputs)
        if check and check(answer):
            answer = self._next_answer(schema, prompt, inputs)
        return answer

    def _next_answer[T: BaseModel](
        self, schema: type[T], prompt: Prompt, inputs: dict[str, str]
    ) -> T:
        """Record one call and take its answer from the script."""
        default = self.defaults.get(schema)
        if isinstance(default, schema) and not (
            self._answers and isinstance(self._answers[0], schema)
        ):
            return default
        self.received.append(inputs)
        self.calls.append(LLMCall("fake", prompt.label, 0, 0, 0.0))
        assert self._answers, f"FakeLLM has no answer left for {prompt.label}"
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, schema), f"Expected {schema.__name__}, got {type(answer)}"
        return answer
