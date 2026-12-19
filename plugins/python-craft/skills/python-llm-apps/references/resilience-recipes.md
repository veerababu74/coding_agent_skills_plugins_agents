# Resilience recipes

Condensed from `examples/support-assistant` (full, tested versions live there:
`domain/ports.py`, `infrastructure/anthropic_chat.py`,
`infrastructure/resilience.py`, `application/answer_question.py`).

## The port

```python
from typing import Protocol


class ChatModel(Protocol):
    @property
    def name(self) -> str: ...

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Raise LLMUnavailableError (transient) or LLMRequestError (permanent)."""
        ...
```

`ChatRequest` holds `system`, `messages`, `max_tokens`, `tools`;
`ChatResponse` holds the assistant `message`, a `StopReason` enum, the
`model` that answered, `usage`, `refusal_category` and `fallback_used`.

## Error mapping (Anthropic SDK)

```python
import anthropic

TRANSIENT_STATUS = frozenset({408, 409, 429})


def translate_error(exc: anthropic.APIError) -> LLMError:
    if isinstance(exc, anthropic.APIConnectionError):  # includes timeouts
        return LLMUnavailableError(f"connection failed: {exc}")
    if isinstance(exc, anthropic.APIStatusError):
        message = f"HTTP {exc.status_code} (request {exc.request_id})"
        if exc.status_code >= 500 or exc.status_code in TRANSIENT_STATUS:
            return LLMUnavailableError(message)
        return LLMRequestError(message)  # 400/401/403/404: fix code or config
    return LLMUnavailableError(f"unexpected response: {exc}")
```

Log `exc.request_id` / `response._request_id`: support can trace a call by it.

## Reading a response safely

```python
STOP_REASONS = {
    "end_turn": StopReason.END_TURN,
    "stop_sequence": StopReason.END_TURN,
    "max_tokens": StopReason.MAX_TOKENS,
    "tool_use": StopReason.TOOL_USE,
    "refusal": StopReason.REFUSAL,
}

texts, calls = [], []
for block in response.content:
    if block.type == "text":
        texts.append(block.text)
    elif block.type == "tool_use":
        calls.append(ToolCall(block.id, block.name, dict(block.input)))
stop = STOP_REASONS.get(response.stop_reason, StopReason.OTHER)
category = response.stop_details.category if response.stop_details else None
served_by = next(
    (i.model for i in response.usage.iterations or () if i.type == "fallback_message"),
    None,
)  # set when a server-side refusal fallback answered
```

## Circuit breaker

```python
class CircuitBreakerChatModel:
    def __init__(self, inner: ChatModel, clock: MonotonicClock, policy: BreakerPolicy) -> None:
        self._inner, self._clock, self._policy = inner, clock, policy
        self._failures, self._opened_at = 0, None

    @property
    def state(self) -> BreakerState:
        if self._opened_at is None:
            return BreakerState.CLOSED
        if self._clock() - self._opened_at >= self._policy.reset_seconds:
            return BreakerState.HALF_OPEN  # let one trial call through
        return BreakerState.OPEN

    def complete(self, request: ChatRequest) -> ChatResponse:
        if self.state is BreakerState.OPEN:
            raise CircuitOpenError(self.name)  # a subclass of LLMUnavailableError
        try:
            response = self._inner.complete(request)
        except LLMUnavailableError:
            self._failures += 1
            if (
                self.state is BreakerState.HALF_OPEN
                or self._failures >= self._policy.failure_threshold
            ):
                self._opened_at = self._clock()
            raise
        self._failures, self._opened_at = 0, None
        return response
```

Only transient errors count; a bad request must not open the breaker. Inject
the clock (`time.monotonic` in production, a fake in tests).

## Fallback chain

```python
class FallbackChatModel:
    def complete(self, request: ChatRequest) -> ChatResponse:
        last_error = None
        for position, model in enumerate(self._models):
            try:
                response = model.complete(request)
            except LLMUnavailableError as exc:  # permanent errors propagate
                last_error = exc
                continue
            return replace(response, fallback_used=position > 0)
        raise LLMUnavailableError("every model in the chain failed") from last_error
```

Order the chain by preference (quality first, then a cheaper or different
provider). Record `llm.fallback` as a span event and `fallback_used` in
metrics, so a silent switch to the backup model is visible on dashboards.

## Graceful degradation in the use case

```python
try:
    response = self._model.complete(request)
except LLMUnavailableError:
    logger.warning("all models unavailable, degrading", exc_info=True)
    return degraded_answer(chunks)  # best passages, clearly labelled, status DEGRADED
return to_answer(response, chunks)
```

Other degradations: a cached answer for a repeated question, a smaller local
model, a queue-and-email-later reply, or a handoff to a human. Always tell
the user which one they got (an explicit status field), never pretend.

## Wiring (composition root)

```python
def claude_chain(settings: Settings, client: anthropic.Anthropic) -> ChatModel:
    options = AnthropicOptions(
        server_fallbacks=settings.server_fallbacks, effort=settings.llm_effort
    )
    policy = BreakerPolicy(settings.breaker_failures, settings.breaker_reset_seconds)
    return FallbackChatModel(
        [
            CircuitBreakerChatModel(
                instrument(AnthropicChatModel(client, model_id, options), settings),
                time.monotonic,
                policy,
            )
            for model_id in settings.llm_models
        ]
    )


PROVIDERS = {"anthropic": claude_chain, "offline": offline_model}  # add one line per provider
```

## Testing the adapter without the network

Use the real SDK with a mock transport, so request building, retries,
parsing and exception types are all exercised:

```python
import anthropic
import httpx2


def handler(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(
        429, json={"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}}
    )


client = anthropic.Anthropic(
    api_key="test",
    timeout=5.0,
    max_retries=0,
    http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
)
```
