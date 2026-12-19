"""Resilience decorators for any ``ChatModel``: circuit breaker and fallback chain.

They implement the same port as the models they wrap, so they stack::

    FallbackChatModel([
        CircuitBreakerChatModel(primary, ...),
        CircuitBreakerChatModel(secondary, ...),
    ])

How a failure flows: the SDK retries a transient error a couple of times; if it
still fails, the breaker counts it; after ``failure_threshold`` failures in a row
the breaker opens and calls skip that model instantly for ``reset_seconds``;
meanwhile the fallback chain sends traffic to the next model. Permanent errors
(bad request, bad key) are raised at once: another model would fail the same way.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from opentelemetry import trace

from support_assistant.domain.errors import CircuitOpenError, LLMUnavailableError
from support_assistant.domain.models import ChatRequest, ChatResponse, StopReason
from support_assistant.domain.ports import ChatModel, MonotonicClock

logger = logging.getLogger(__name__)


class BreakerState(StrEnum):
    """Closed: calls flow. Open: calls are skipped. Half-open: one trial call."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass(frozen=True, slots=True)
class BreakerPolicy:
    """When to open the breaker and how long to wait before trying again."""

    failure_threshold: int = 3
    reset_seconds: float = 30.0


class CircuitBreakerChatModel:
    """Stops calling a model that keeps failing, so we fail fast and fall back.

    Not thread-safe by design: create one per worker process, or guard it with
    a lock if many threads share it.
    """

    def __init__(
        self, inner: ChatModel, clock: MonotonicClock, policy: BreakerPolicy | None = None
    ) -> None:
        """Wrap ``inner``; ``clock`` returns monotonic seconds."""
        self._inner = inner
        self._clock = clock
        self._policy = policy or BreakerPolicy()
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def name(self) -> str:
        """The wrapped model's name."""
        return self._inner.name

    @property
    def state(self) -> BreakerState:
        """Current state, derived from failures and the clock."""
        if self._opened_at is None:
            return BreakerState.CLOSED
        if self._clock() - self._opened_at >= self._policy.reset_seconds:
            return BreakerState.HALF_OPEN
        return BreakerState.OPEN

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Call through unless open; count transient failures."""
        if self.state is BreakerState.OPEN:
            raise CircuitOpenError(f"circuit open for {self.name}")
        try:
            response = self._inner.complete(request)
        except LLMUnavailableError:
            self._record_failure()
            raise
        self._failures, self._opened_at = 0, None
        return response

    def _record_failure(self) -> None:
        self._failures += 1
        half_open = self.state is BreakerState.HALF_OPEN
        if half_open or self._failures >= self._policy.failure_threshold:
            self._opened_at = self._clock()
            logger.warning("circuit opened", extra={"model": self.name, "failures": self._failures})


class FallbackChatModel:
    """Tries each model in order until one answers.

    Falls through on ``LLMUnavailableError`` (including an open breaker). With
    ``fallback_on_refusal`` it also tries the next model when one refuses: use it
    for providers without server-side refusal fallbacks.
    """

    def __init__(self, models: Sequence[ChatModel], *, fallback_on_refusal: bool = False) -> None:
        """``models`` in priority order; the first is the primary."""
        if not models:
            raise ValueError("FallbackChatModel needs at least one model")
        self._models = tuple(models)
        self._fallback_on_refusal = fallback_on_refusal

    @property
    def name(self) -> str:
        """All model names, primary first."""
        return " > ".join(model.name for model in self._models)

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Return the first successful reply; raise the last error if all fail."""
        last_error: LLMUnavailableError | None = None
        response: ChatResponse | None = None
        for position, model in enumerate(self._models):
            try:
                response = model.complete(request)
            except LLMUnavailableError as exc:
                logger.warning("model unavailable, trying next", extra={"model": model.name})
                last_error = exc
                continue
            if position:
                response = self._mark_fallback(response, model.name)
            if not self._should_skip(response):
                return response
        if response is not None:
            return response  # every model refused: return the last refusal
        raise LLMUnavailableError("every model in the chain failed") from last_error

    def _should_skip(self, response: ChatResponse) -> bool:
        return self._fallback_on_refusal and response.stop_reason is StopReason.REFUSAL

    @staticmethod
    def _mark_fallback(response: ChatResponse, model: str) -> ChatResponse:
        trace.get_current_span().add_event("llm.fallback", {"llm.model": model})
        return replace(response, fallback_used=True)
