# Support Assistant: production RAG + agent reference

A small customer-support assistant that shows how to build LLM features that
survive production: answers from your documents with citations, says "I
don't know" instead of guessing, keeps working when a model is down, and
tells you exactly what happened through traces, metrics and evals.

Runs **offline by default** (a deterministic extractive model, no key
needed), and calls **Claude** through the official `anthropic` SDK when
`APP_LLM_PROVIDER=anthropic`.

```bash
uv sync
uv run support-assistant ask "How long does a refund take?"
uv run support-assistant agent "My order 1042 arrived broken, I want a person"
uv run support-assistant eval            # golden dataset, exits 1 below 90%
make check                               # lint, types, layers, design, security, ai, tests, eval

# With Claude (sign in once, or set ANTHROPIC_API_KEY):
ant auth login
APP_LLM_PROVIDER=anthropic APP_TELEMETRY=console uv run support-assistant ask "What does PAY-402 mean?"
```

## What it demonstrates

| Concern | How | File |
|---|---|---|
| Provider independence | `ChatModel` Protocol; Claude is one adapter | `domain/ports.py`, `infrastructure/anthropic_chat.py` |
| Retries | SDK `max_retries` with backoff; no extra loops | `bootstrap.build_client` |
| Timeouts | explicit per-attempt timeout from config | `config.py` |
| Model fallback | chain of models, primary first | `infrastructure/resilience.py` (`FallbackChatModel`) |
| Fail fast | circuit breaker per model | `CircuitBreakerChatModel` |
| Refusals | Claude server-side refusal fallback (`fallbacks="default"`) | `AnthropicChatModel` |
| Degradation | all models down -> best passages, status `DEGRADED` | `application/answer_question.py` |
| Hallucination | hybrid retrieval, relevance floor, "I don't know", validated citations | `infrastructure/retrieval.py`, `answer_question.py` |
| Prompt injection | constant system prompt; escaped documents and question in tags | `application/prompts.py` |
| Agent safety | step/token/time budgets, `is_error` tool results, approval for side effects, idempotent tickets | `application/agent.py`, `application/tools.py` |
| Tracing | OpenTelemetry spans for RAG, agent steps, tools and model calls (+ SDK spans) | `infrastructure/telemetry.py` |
| Metrics | latency, tokens, cost, outcome (refusal/unavailable), fallbacks | `InstrumentedChatModel` |
| Evals | JSONL golden set, deterministic graders, LLM judge, CI gate | `evaluation/`, `evals/golden.jsonl` |
| Multi-tenancy | tenant filter inside retrieval; tenant from auth, not the body | `retrieval.py`, `interfaces/api/app.py` |

## Architecture

```
interfaces (CLI, FastAPI)  ->  bootstrap (composition root)  ->  infrastructure | evaluation
                                                                 ->  application  ->  domain
```

`domain` and `application` never import the SDK, FastAPI or Pydantic
(import-linter contracts in `pyproject.toml`). The chat model is a stack of
decorators built in `bootstrap.py`:

```
FallbackChatModel([
    CircuitBreakerChatModel(InstrumentedChatModel(AnthropicChatModel(client, "claude-opus-5-5"))),
    CircuitBreakerChatModel(InstrumentedChatModel(AnthropicChatModel(client, "claude-sonnet-5-5"))),
])
```

## Answer statuses

`answered` (with citations) · `no_context` (nothing relevant; no model call)
· `refused` · `degraded` (models unavailable; passages returned) ·
`truncated` (hit `max_tokens`).

## Configuration (`APP_*` environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `APP_LLM_PROVIDER` | `offline` | `anthropic` or `offline` |
| `APP_LLM_MODELS` | `claude-opus-5-5,claude-sonnet-5-5` | fallback chain, primary first |
| `APP_LLM_TIMEOUT_SECONDS` | `60` | per-attempt timeout |
| `APP_LLM_MAX_RETRIES` | `2` | SDK retries for transient errors |
| `APP_LLM_EFFORT` | model default | `low` ... `max` |
| `APP_SERVER_FALLBACKS` | `true` | Claude server-side refusal fallback |
| `APP_TELEMETRY` | `none` | `none`, `console` or `otlp` (`OTEL_EXPORTER_OTLP_ENDPOINT`) |
| `APP_TRACE_CONTENT` | `metadata_only` | `content` records prompts/answers in SDK spans |
| `APP_DOCS_DIR` | `data/docs` | Markdown help-center documents |

Prices for cost metrics are in `config.MODEL_PRICES`; check current pricing
before relying on them.

## Tests

- `tests/unit`: use cases, agent, resilience, retrieval, evals, telemetry with fakes.
- `tests/integration`: the **real Anthropic SDK** against `httpx2.MockTransport`
  (request shape, server-side fallback, refusal parsing, error mapping, SDK
  retries, thinking-block replay) and the full wiring (fallback to the second
  model, breakers opening, degradation).
- `tests/api`: FastAPI endpoints.
- `tests/integration/test_live_claude.py`: optional, real API
  (`APP_LIVE_TESTS=1 uv run pytest -m live`; costs a few cents).

## Replacing the parts

- Real embeddings: implement `Embedder` (e.g. an embedding API) and keep `HybridRetriever`.
- Real vector store: implement `VectorStore` (pgvector, Qdrant, OpenSearch).
- Another provider: implement `ChatModel`, add one line to `PROVIDERS` in `bootstrap.py`.
- Real ticketing: implement `TicketDesk`.

## Documentation

`docs/architecture.md` describes the components and every end-to-end scenario
with sequence diagrams; `docs/modules/` has one page per package (what is
inside, how it works, how it connects, examples, Mermaid diagrams). Refresh
the generated parts after a code change with `make docs-outline`; `make docs`
checks the pages (part of `make check`) and `make docs-render` renders every
diagram (needs Node).
