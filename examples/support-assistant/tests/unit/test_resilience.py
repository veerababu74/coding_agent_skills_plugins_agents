import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from support_assistant.domain.errors import CircuitOpenError, LLMRequestError, LLMUnavailableError
from support_assistant.domain.models import ChatRequest, StopReason
from support_assistant.infrastructure.resilience import (
    BreakerPolicy,
    BreakerState,
    CircuitBreakerChatModel,
    FallbackChatModel,
)
from tests.fakes import FakeChatModel, FakeClock, Step, reply

REQUEST = ChatRequest(system="s", messages=())
DOWN = LLMUnavailableError("503")


def breaker(*steps: Step, clock: FakeClock | None = None) -> CircuitBreakerChatModel:
    return CircuitBreakerChatModel(
        FakeChatModel(list(steps)),
        clock or FakeClock(),
        BreakerPolicy(2, reset_seconds=30),
    )


def fail(model: CircuitBreakerChatModel, times: int) -> None:
    for _ in range(times):
        with pytest.raises(LLMUnavailableError):
            model.complete(REQUEST)


def test_breaker_opens_after_consecutive_failures() -> None:
    model = breaker(DOWN)
    fail(model, 2)
    assert model.state is BreakerState.OPEN
    with pytest.raises(CircuitOpenError):
        model.complete(REQUEST)


def test_open_breaker_does_not_call_the_model() -> None:
    inner = FakeChatModel([DOWN])
    model = CircuitBreakerChatModel(inner, FakeClock(), BreakerPolicy(1, 30))
    fail(model, 2)
    assert len(inner.requests) == 1


def test_success_resets_the_failure_count() -> None:
    model = breaker(DOWN, reply("ok"), DOWN)
    fail(model, 1)
    model.complete(REQUEST)
    fail(model, 1)
    assert model.state is BreakerState.CLOSED


def test_half_open_trial_success_closes() -> None:
    clock = FakeClock()
    model = breaker(DOWN, DOWN, reply("ok"), clock=clock)
    fail(model, 2)
    clock.advance(30)
    assert model.state is BreakerState.HALF_OPEN
    assert model.complete(REQUEST).text == "ok"
    assert model.state.value == "closed"  # mypy narrows the property; compare the value


def test_half_open_trial_failure_reopens() -> None:
    clock = FakeClock()
    model = breaker(DOWN, clock=clock)
    fail(model, 2)
    clock.advance(30)
    fail(model, 1)
    assert model.state is BreakerState.OPEN


def test_permanent_errors_do_not_trip_the_breaker() -> None:
    model = breaker(LLMRequestError("400"))
    for _ in range(3):
        with pytest.raises(LLMRequestError):
            model.complete(REQUEST)
    assert model.state is BreakerState.CLOSED


def test_chain_uses_the_primary_when_healthy() -> None:
    chain = FallbackChatModel([FakeChatModel([reply("a")], "p"), FakeChatModel([reply("b")], "s")])
    response = chain.complete(REQUEST)
    assert (response.text, response.fallback_used) == ("a", False)
    assert chain.name == "p > s"


def test_chain_falls_back_and_marks_the_reply(spans: InMemorySpanExporter) -> None:
    chain = FallbackChatModel([FakeChatModel([DOWN], "p"), FakeChatModel([reply("b")], "s")])
    with trace.get_tracer("test").start_as_current_span("request"):
        response = chain.complete(REQUEST)
    assert (response.text, response.fallback_used) == ("b", True)
    (span,) = spans.get_finished_spans()
    assert [event.name for event in span.events] == ["llm.fallback"]


def test_chain_raises_when_every_model_is_down() -> None:
    chain = FallbackChatModel([FakeChatModel([DOWN]), FakeChatModel([CircuitOpenError("open")])])
    with pytest.raises(LLMUnavailableError, match="every model"):
        chain.complete(REQUEST)


def test_chain_does_not_fall_back_on_permanent_errors() -> None:
    secondary = FakeChatModel([reply("b")])
    chain = FallbackChatModel([FakeChatModel([LLMRequestError("bad key")]), secondary])
    with pytest.raises(LLMRequestError):
        chain.complete(REQUEST)
    assert secondary.requests == []


def test_refusal_fallback_is_opt_in() -> None:
    refused = reply("no", StopReason.REFUSAL)
    models = [FakeChatModel([refused]), FakeChatModel([reply("yes")])]
    assert FallbackChatModel(models).complete(REQUEST).stop_reason is StopReason.REFUSAL
    opted_in = FallbackChatModel(models, fallback_on_refusal=True)
    assert opted_in.complete(REQUEST).text == "yes"


def test_last_refusal_is_returned_when_all_refuse() -> None:
    refused = reply("no", StopReason.REFUSAL)
    chain = FallbackChatModel(
        [FakeChatModel([refused]), FakeChatModel([refused])], fallback_on_refusal=True
    )
    assert chain.complete(REQUEST).stop_reason is StopReason.REFUSAL


def test_chain_needs_a_model() -> None:
    with pytest.raises(ValueError, match="at least one"):
        FallbackChatModel([])
