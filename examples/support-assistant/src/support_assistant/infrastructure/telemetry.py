"""OpenTelemetry setup and an instrumented ``ChatModel`` decorator.

One trace per request shows the whole story: ``rag.answer`` > ``rag.retrieve``
> ``chat <model>`` > the Anthropic SDK's own span. Metrics answer the questions
dashboards and alerts need: how slow (p50/p95 latency), how expensive (tokens,
dollars), how healthy (error, refusal and fallback rates).

Attribute names follow the OpenTelemetry GenAI semantic conventions
(``gen_ai.*``) so any OTel backend (Grafana, Honeycomb, Datadog, Langfuse,
Phoenix...) understands them. Prompts and answers are not recorded unless
``APP_TRACE_CONTENT=content``: they can contain personal data.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.metrics import Meter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)
from opentelemetry.trace import Status, StatusCode

from support_assistant.domain.errors import LLMError, LLMUnavailableError
from support_assistant.domain.models import ChatRequest, ChatResponse, StopReason
from support_assistant.domain.ports import ChatModel, MonotonicClock

tracer = trace.get_tracer(__name__)
PER_MILLION = 1_000_000


class Exporter(StrEnum):
    """Where telemetry goes."""

    NONE = "none"
    CONSOLE = "console"  # traces printed to stdout; for local debugging
    OTLP = "otlp"  # traces and metrics to OTEL_EXPORTER_OTLP_ENDPOINT


@dataclass(frozen=True, slots=True)
class Price:
    """USD per million tokens."""

    input: float
    output: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        """Dollar cost of one call."""
        return (input_tokens * self.input + output_tokens * self.output) / PER_MILLION


@dataclass(frozen=True, slots=True)
class Telemetry:
    """Providers to pass to clients and to shut down on exit (flushes buffers)."""

    tracer_provider: TracerProvider
    meter_provider: MeterProvider

    def shutdown(self) -> None:
        """Flush and stop exporters."""
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()


def setup_telemetry(service: str, exporter: Exporter) -> Telemetry:
    """Create and register global providers. Call once, before the first LLM call."""
    resource = Resource.create({"service.name": service})
    tracer_provider = TracerProvider(resource=resource)
    readers = []
    if exporter is Exporter.CONSOLE:
        tracer_provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    elif exporter is Exporter.OTLP:
        tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        readers.append(PeriodicExportingMetricReader(OTLPMetricExporter()))
    meter_provider = MeterProvider(resource=resource, metric_readers=readers)
    trace.set_tracer_provider(tracer_provider)
    metrics.set_meter_provider(meter_provider)
    return Telemetry(tracer_provider, meter_provider)


class InstrumentedChatModel:
    """Adds a span, latency, token, cost and outcome metrics to any ``ChatModel``."""

    def __init__(
        self,
        inner: ChatModel,
        meter: Meter,
        clock: MonotonicClock,
        prices: Mapping[str, Price] | None = None,
    ) -> None:
        """Wrap ``inner``; ``prices`` maps model id to price for cost tracking."""
        self._inner = inner
        self._clock = clock
        self._prices = dict(prices or {})
        self._duration = meter.create_histogram(
            "gen_ai.client.operation.duration", unit="s", description="LLM call latency"
        )
        self._tokens = meter.create_counter(
            "gen_ai.client.token.usage", unit="{token}", description="Tokens billed"
        )
        self._cost = meter.create_counter("llm.cost", unit="USD", description="Spend")
        self._calls = meter.create_counter("llm.calls", description="Calls by outcome")

    @property
    def name(self) -> str:
        """The wrapped model's name."""
        return self._inner.name

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Call the model inside a span and record its metrics."""
        base = {"gen_ai.operation.name": "chat", "gen_ai.request.model": self.name}
        with tracer.start_as_current_span(f"chat {self.name}", attributes=base) as span:
            started = self._clock()
            try:
                response = self._inner.complete(request)
            except LLMError as exc:
                self._record_failure(span, exc, base)
                raise
            finally:
                self._duration.record(self._clock() - started, base)
            self._record_success(span, response, base)
            return response

    def _record_failure(self, span: trace.Span, exc: LLMError, base: dict[str, str]) -> None:
        outcome = "unavailable" if isinstance(exc, LLMUnavailableError) else "error"
        span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
        span.set_attribute("error.type", type(exc).__name__)
        self._calls.add(1, {**base, "outcome": outcome})

    def _record_success(
        self, span: trace.Span, response: ChatResponse, base: dict[str, str]
    ) -> None:
        usage = response.usage
        span.set_attributes(
            {
                "gen_ai.response.model": response.model,
                "gen_ai.usage.input_tokens": usage.input_tokens,
                "gen_ai.usage.output_tokens": usage.output_tokens,
                "gen_ai.response.finish_reasons": [response.stop_reason.value],
                "llm.fallback_used": response.fallback_used,
            }
        )
        self._tokens.add(usage.input_tokens, {**base, "gen_ai.token.type": "input"})
        self._tokens.add(usage.output_tokens, {**base, "gen_ai.token.type": "output"})
        if (price := self._prices.get(response.model)) is not None:
            cost = price.cost(usage.input_tokens, usage.output_tokens)
            span.set_attribute("llm.cost_usd", cost)
            self._cost.add(cost, base)
        refused = response.stop_reason is StopReason.REFUSAL
        outcome = "refusal" if refused else "ok"
        self._calls.add(1, {**base, "outcome": outcome, "fallback": response.fallback_used})
