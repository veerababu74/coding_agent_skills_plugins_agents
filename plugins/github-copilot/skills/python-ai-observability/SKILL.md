---
name: python-ai-observability
description: Trace, monitor and alert on LLM, RAG and agent systems in Python with OpenTelemetry - the Anthropic SDK's native spans, your own spans around retrieval, tools and agent steps, GenAI semantic-convention attributes, latency/token/cost/error/refusal/fallback metrics, request ids, privacy-safe content modes, dashboards, SLOs and alerts, and turning production traces into eval cases. Use when adding tracing or metrics to AI code, debugging a bad answer, tracking LLM spend, or setting up monitoring for an AI feature.
---

# Observability for AI Features

You cannot fix what you cannot see. For every answer you need to be able to
answer: what was retrieved, which prompt version and model ran, did a
fallback happen, how long did each step take, how many tokens and dollars,
and why did it stop.

Reference: `examples/support-assistant/src/support_assistant/infrastructure/telemetry.py`.

## One trace per request

```
POST /v1/answers                              (web framework span)
└─ rag.answer  prompt.version=2026-12-01 rag.status=answered
   ├─ rag.retrieve  rag.chunks=3 rag.chunk_ids=[...]
   └─ chat claude-opus-5-5   gen_ai.usage.* llm.cost_usd llm.fallback_used
      └─ anthropic.messages.create          (the SDK's own span)
agent.run
├─ agent.step  agent.step=1 agent.stop_reason=tool_use
│  └─ chat claude-opus-5-5
├─ agent.tool  tool.name=search_knowledge_base tool.is_error=false
└─ agent.step  agent.step=2 agent.stop_reason=end_turn
```

## Set it up

```python
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

provider = TracerProvider(resource=Resource.create({"service.name": "support-assistant"}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))  # OTEL_EXPORTER_OTLP_ENDPOINT
trace.set_tracer_provider(provider)  # before the first LLM call

client = anthropic.Anthropic(
    timeout=60.0,
    max_retries=2,
    open_telemetry={"traces": {"content_mode": "metadata_only"}},  # uses the global provider
)
```

- Configure once at process start (entry point), never on import; shut the
  providers down on exit so buffered spans are flushed.
- Use `BatchSpanProcessor` + OTLP in production; console only locally.
- Any OTel backend works: Grafana Tempo, Honeycomb, Datadog, Jaeger,
  Langfuse, Arize Phoenix. Your code stays the same.

## What to record

Spans (attribute names from the OTel GenAI conventions where they exist):

| Span | Attributes |
|---|---|
| `chat <model>` | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `llm.cost_usd`, `llm.fallback_used`, `error.type` |
| `rag.retrieve` | `rag.chunks`, `rag.chunk_ids` |
| `rag.answer` | `prompt.name`, `prompt.version`, `rag.status` |
| `agent.step` / `agent.tool` | `agent.step`, `agent.stop_reason`, `tool.name`, `tool.is_error` |

Metrics (from an `InstrumentedChatModel` decorator around each model):

| Metric | Type | Use |
|---|---|---|
| `gen_ai.client.operation.duration` (s) | histogram | p50/p95/p99 latency per model |
| `gen_ai.client.token.usage` | counter, `gen_ai.token.type` | token spend, input vs output |
| `llm.cost` (USD) | counter | spend per model / feature; budget alerts |
| `llm.calls` | counter, `outcome` = ok / refusal / unavailable / error, `fallback` | error, refusal and fallback rates |

Logs: structured JSON with `request_id` (the provider's request id too),
model, status, tokens. Never the prompt or answer text by default.

## Privacy

Prompts and answers often contain personal data. Default to
`content_mode: "metadata_only"` and metadata-only spans; switch to content
mode only in a controlled environment, with retention limits and redaction.
Never put secrets or full documents in span attributes.

## Dashboards and alerts

Dashboard per AI feature: requests, p95 latency, error rate, refusal rate,
fallback rate, breaker opens, tokens and cost per hour, answer status mix
(answered / no_context / degraded), agent steps per run and limit hits.

Alert on symptoms users feel, with SLOs:

- p95 latency above target for 10 minutes
- error + degraded rate above budget (e.g. 2%)
- fallback rate spike (primary model unhealthy) or any breaker stuck open
- cost per hour above forecast (runaway agent, prompt bloat)
- `no_context` rate jump (index broken or stale)

## From traces to evals

Sample production traces with bad outcomes (user thumbs-down, `no_context`
on a question that should work, refusals, limit hits), strip personal data,
and add them as eval cases. That closes the loop: observe, add a case, fix,
prove with the eval, ship (`python-ai-evals`).

## Testing telemetry

Register an `InMemorySpanExporter` once per test session and assert on
span names and attributes; pass a `MeterProvider` with an
`InMemoryMetricReader` into the instrumented model and assert on data
points. Inject the clock so durations are exact.

## Checklist

- [ ] Provider configured at startup, flushed on exit; OTLP in production.
- [ ] SDK spans nest under your own `rag.*` / `agent.*` spans.
- [ ] Latency, tokens, cost, outcome (refusal/fallback) metrics per model.
- [ ] Metadata-only by default; no secrets or PII in attributes or logs.
- [ ] Dashboards + SLO alerts; bad traces feed the eval set.
