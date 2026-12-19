import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from support_assistant.domain.errors import LLMRequestError, LLMUnavailableError
from support_assistant.domain.models import ChatRequest, StopReason
from support_assistant.infrastructure.telemetry import (
    Exporter,
    InstrumentedChatModel,
    Price,
    setup_telemetry,
)
from tests.fakes import FakeChatModel, FakeClock, reply

REQUEST = ChatRequest(system="s", messages=())


def instrumented(*steps: object) -> tuple[InstrumentedChatModel, InMemoryMetricReader]:
    reader = InMemoryMetricReader()
    meter = MeterProvider(metric_readers=[reader]).get_meter("test")
    clock = FakeClock()
    model = FakeChatModel(list(steps), name="m", on_call=lambda: clock.advance(0.5))  # type: ignore[arg-type]
    return InstrumentedChatModel(model, meter, clock, {"m": Price(4.0, 20.0)}), reader


def metric_points(reader: InMemoryMetricReader) -> dict[str, list]:  # type: ignore[type-arg]
    data = reader.get_metrics_data()
    assert data is not None
    return {
        metric.name: list(metric.data.data_points)
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
    }


def test_success_records_span_tokens_and_cost(spans: InMemorySpanExporter) -> None:
    model, reader = instrumented(reply("hi", model="m", tokens=1_000))
    model.complete(REQUEST)
    (span,) = spans.get_finished_spans()
    attributes = dict(span.attributes or {})
    assert span.name == "chat m"
    assert attributes["gen_ai.usage.input_tokens"] == 1_000
    assert attributes["llm.cost_usd"] == pytest.approx(0.024)
    points = metric_points(reader)
    assert points["gen_ai.client.operation.duration"][0].sum == 0.5
    assert sum(p.value for p in points["gen_ai.client.token.usage"]) == 2_000
    assert points["llm.calls"][0].attributes["outcome"] == "ok"


def test_refusals_are_counted(spans: InMemorySpanExporter) -> None:
    model, reader = instrumented(reply("no", StopReason.REFUSAL, model="m"))
    model.complete(REQUEST)
    assert metric_points(reader)["llm.calls"][0].attributes["outcome"] == "refusal"
    assert spans.get_finished_spans()


@pytest.mark.parametrize(
    ("error", "outcome"),
    [(LLMUnavailableError("503"), "unavailable"), (LLMRequestError("400"), "error")],
)
def test_failures_mark_the_span_and_count(
    spans: InMemorySpanExporter, error: Exception, outcome: str
) -> None:
    model, reader = instrumented(error)
    with pytest.raises(type(error)):
        model.complete(REQUEST)
    (span,) = spans.get_finished_spans()
    assert span.status.status_code is StatusCode.ERROR
    points = metric_points(reader)
    assert points["llm.calls"][0].attributes["outcome"] == outcome
    assert points["gen_ai.client.operation.duration"][0].count == 1


def test_unknown_model_price_records_no_cost(spans: InMemorySpanExporter) -> None:
    model, _ = instrumented(reply("hi", model="other"))
    model.complete(REQUEST)
    assert "llm.cost_usd" not in (spans.get_finished_spans()[0].attributes or {})


def test_setup_telemetry_builds_providers_that_shut_down() -> None:
    telemetry = setup_telemetry("svc", Exporter.CONSOLE)
    assert telemetry.tracer_provider.resource.attributes["service.name"] == "svc"
    telemetry.shutdown()
