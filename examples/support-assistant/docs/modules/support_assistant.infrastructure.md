# `support_assistant.infrastructure`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Adapters for the domain ports. Each one is replaceable without touching the
use cases; `bootstrap` chooses and stacks them.

| Port | Adapter | Role |
|---|---|---|
| `ChatModel` | `AnthropicChatModel` | Claude through the official SDK: strict tools, adaptive thinking, effort, server-side refusal fallbacks, error translation. |
| `ChatModel` | `CircuitBreakerChatModel` | Decorator: stops calling a model that keeps failing (`BreakerPolicy`, `BreakerState`). |
| `ChatModel` | `FallbackChatModel` | Decorator: tries models in order; marks `fallback_used`. |
| `ChatModel` | `InstrumentedChatModel` | Decorator: span plus GenAI metrics (duration, tokens, cost, outcome). |
| `ChatModel` | `ExtractiveChatModel` | Offline, deterministic, no key: for tests, CI and evals. |
| `Embedder` | `HashingEmbedder` | Feature hashing; swap for a real embedding model. |
| `VectorStore` | `InMemoryVectorStore` | Cosine search filtered by tenant. |
| `KeywordIndex` | `BM25Index` | Exact-term search. |
| `Retriever` | `HybridRetriever` | Vector + BM25 fused with reciprocal rank fusion, with relevance floors. |
| `TicketDesk` | `InMemoryTicketDesk` | Idempotent by key. |

The decorators all implement `ChatModel`, so they stack in any order and
each one does one job (Decorator pattern, Single Responsibility).

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Adapters for the domain ports: Claude, resilience wrappers, telemetry, retrieval, tickets. |
| `anthropic_chat.py` | ``ChatModel`` adapter for Claude, using the official ``anthropic`` SDK. |
| `documents.py` | Load help-center documents from Markdown files. |
| `offline_chat.py` | A deterministic, offline ``ChatModel``: no API key, no network, no cost. |
| `resilience.py` | Resilience decorators for any ``ChatModel``: circuit breaker and fallback chain. |
| `retrieval.py` | Offline retrieval adapters: a hashing embedder, a vector store, BM25 and hybrid fusion. |
| `telemetry.py` | OpenTelemetry setup and an instrumented ``ChatModel`` decorator. |
| `tickets.py` | In-memory ``TicketDesk``; swap for Zendesk, Jira or a database adapter. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class AnthropicOptions {
        <<dataclass>>
        +server_fallbacks: bool
        +effort: str
    }
    class AnthropicChatModel {
        +name: str
        +complete(request) ChatResponse
    }
    class ExtractiveChatModel {
        +complete(request) ChatResponse
    }
    class BreakerState {
        <<enumeration>>
        +CLOSED
        +OPEN
        +HALF_OPEN
    }
    class BreakerPolicy {
        <<dataclass>>
        +failure_threshold: int
        +reset_seconds: float
    }
    class CircuitBreakerChatModel {
        +name: str
        +state: BreakerState
        +complete(request) ChatResponse
    }
    class FallbackChatModel {
        +name: str
        +complete(request) ChatResponse
    }
    class HashingEmbedder {
        <<dataclass>>
        +dimensions: int
        +embed(texts) list
    }
    class InMemoryVectorStore {
        <<dataclass>>
        +_items: dict
        +upsert(chunks, vectors) None
        +search(vector, k, tenant) list~ScoredChunk~
    }
    class BM25Index {
        <<dataclass>>
        +k1: float
        +b: float
        +_chunks: dict
        +_terms: dict
        +upsert(chunks) None
        +search(query, k, tenant) list~ScoredChunk~
    }
    class HybridRetriever {
        <<dataclass>>
        +embedder: Embedder
        +vectors: VectorStore
        +keywords: KeywordIndex
        +min_similarity: float
        +min_keyword_score: float
        +rrf_k: int
        +candidates: int
        +retrieve(query, k, tenant) list~ScoredChunk~
    }
    class Exporter {
        <<enumeration>>
        +NONE
        +CONSOLE
        +OTLP
    }
    class Price {
        <<dataclass>>
        +input: float
        +output: float
        +cost(input_tokens, output_tokens) float
    }
    class Telemetry {
        <<dataclass>>
        +tracer_provider: TracerProvider
        +meter_provider: MeterProvider
        +shutdown() None
    }
    class InstrumentedChatModel {
        +name: str
        +complete(request) ChatResponse
    }
    class InMemoryTicketDesk {
        <<dataclass>>
        +tickets: dict
        +_by_key: dict
        +open_ticket(subject, body, idempotency_key) str
    }
    AnthropicChatModel --> AnthropicOptions : options
    BM25Index --> Chunk : _chunks
    ChatModel <|.. AnthropicChatModel
    ChatModel <|.. CircuitBreakerChatModel
    ChatModel <|.. ExtractiveChatModel
    ChatModel <|.. FallbackChatModel
    ChatModel <|.. InstrumentedChatModel
    CircuitBreakerChatModel --> BreakerPolicy : policy
    CircuitBreakerChatModel --> ChatModel : inner
    Embedder <|.. HashingEmbedder
    FallbackChatModel --> ChatModel : models
    HybridRetriever --> Embedder : embedder
    HybridRetriever --> KeywordIndex : keywords
    HybridRetriever --> VectorStore : vectors
    InMemoryVectorStore --> Chunk : _items
    InstrumentedChatModel --> ChatModel : inner
    InstrumentedChatModel --> Price : prices
    KeywordIndex <|.. BM25Index
    Retriever <|.. HybridRetriever
    TicketDesk <|.. InMemoryTicketDesk
    VectorStore <|.. InMemoryVectorStore
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `AnthropicOptions`

*dataclass* in `anthropic_chat.py`

Per-model request options.

**Create:** `AnthropicOptions(server_fallbacks: bool = True, effort: str | None = None)`

### `AnthropicChatModel`

*class* in `anthropic_chat.py`

Calls one Claude model. Stack decorators around it for breakers and fallbacks.

**Create:** `AnthropicChatModel(client: anthropic.Anthropic, model: str, options: AnthropicOptions | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `name` | property | `name() -> str` | The model id. |
| `complete` | method | `complete(request: ChatRequest) -> ChatResponse` | Send ``request``; raise a domain error on failure. |

### `ExtractiveChatModel`

*class* in `offline_chat.py`

Quotes the best-ranked document's opening sentence.

**Create:** `ExtractiveChatModel()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `complete` | method | `complete(request: ChatRequest) -> ChatResponse` | Reply from the documents in the last user message. |

### `BreakerState`

*enum* in `resilience.py` · bases: `StrEnum`

Closed: calls flow. Open: calls are skipped. Half-open: one trial call.

**Values:** `CLOSED`, `OPEN`, `HALF_OPEN`

### `BreakerPolicy`

*dataclass* in `resilience.py`

When to open the breaker and how long to wait before trying again.

**Create:** `BreakerPolicy(failure_threshold: int = 3, reset_seconds: float = 30.0)`

### `CircuitBreakerChatModel`

*class* in `resilience.py`

Stops calling a model that keeps failing, so we fail fast and fall back.

**Create:** `CircuitBreakerChatModel(inner: ChatModel, clock: MonotonicClock, policy: BreakerPolicy | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `name` | property | `name() -> str` | The wrapped model's name. |
| `state` | property | `state() -> BreakerState` | Current state, derived from failures and the clock. |
| `complete` | method | `complete(request: ChatRequest) -> ChatResponse` | Call through unless open; count transient failures. |

### `FallbackChatModel`

*class* in `resilience.py`

Tries each model in order until one answers.

**Create:** `FallbackChatModel(models: Sequence[ChatModel], *, fallback_on_refusal: bool = False)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `name` | property | `name() -> str` | All model names, primary first. |
| `complete` | method | `complete(request: ChatRequest) -> ChatResponse` | Return the first successful reply; raise the last error if all fail. |

### `HashingEmbedder`

*dataclass* in `retrieval.py`

Deterministic bag-of-words vectors via feature hashing (no model needed).

**Create:** `HashingEmbedder(dimensions: int = 512)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `embed` | method | `embed(texts: Sequence[str]) -> list[list[float]]` | L2-normalised hashed term counts. |

### `InMemoryVectorStore`

*dataclass* in `retrieval.py`

Brute-force cosine search. Fine for thousands of chunks, not millions.

**Create:** `InMemoryVectorStore(_items: dict[str, tuple[Chunk, Vector]] = field(default_factory=dict))`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `upsert` | method | `upsert(chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None` | Insert or replace by chunk id. |
| `search` | method | `search(vector: Vector, k: int, tenant: str) -> list[ScoredChunk]` | Top ``k`` chunks of ``tenant`` by cosine similarity. |

### `BM25Index`

*dataclass* in `retrieval.py`

Okapi BM25 keyword search: exact terms, product codes, error ids.

**Create:** `BM25Index(k1: float = 1.5, b: float = 0.75, _chunks: dict[str, Chunk] = field(default_factory=dict), _terms: dict[str, Counter[str]] = field(default_factory=dict))`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `upsert` | method | `upsert(chunks: Sequence[Chunk]) -> None` | Insert or replace by chunk id. |
| `search` | method | `search(query: str, k: int, tenant: str) -> list[ScoredChunk]` | Top ``k`` chunks of ``tenant`` with a positive BM25 score. |

### `HybridRetriever`

*dataclass* in `retrieval.py`

Vector + keyword search fused with Reciprocal Rank Fusion (RRF).

**Create:** `HybridRetriever(embedder: Embedder, vectors: VectorStore, keywords: KeywordIndex, min_similarity: float = 0.35, min_keyword_score: float = 1.5, rrf_k: int = 60, candidates: int = 20)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `retrieve` | method | `retrieve(query: str, k: int, tenant: str) -> list[ScoredChunk]` | Fused top ``k`` relevant chunks for ``tenant``. |

### `Exporter`

*enum* in `telemetry.py` · bases: `StrEnum`

Where telemetry goes.

**Values:** `NONE`, `CONSOLE`, `OTLP`

### `Price`

*dataclass* in `telemetry.py`

USD per million tokens.

**Create:** `Price(input: float, output: float)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `cost` | method | `cost(input_tokens: int, output_tokens: int) -> float` | Dollar cost of one call. |

### `Telemetry`

*dataclass* in `telemetry.py`

Providers to pass to clients and to shut down on exit (flushes buffers).

**Create:** `Telemetry(tracer_provider: TracerProvider, meter_provider: MeterProvider)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `shutdown` | method | `shutdown() -> None` | Flush and stop exporters. |

### `InstrumentedChatModel`

*class* in `telemetry.py`

Adds a span, latency, token, cost and outcome metrics to any ``ChatModel``.

**Create:** `InstrumentedChatModel(inner: ChatModel, meter: Meter, clock: MonotonicClock, prices: Mapping[str, Price] | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `name` | property | `name() -> str` | The wrapped model's name. |
| `complete` | method | `complete(request: ChatRequest) -> ChatResponse` | Call the model inside a span and record its metrics. |

### `InMemoryTicketDesk`

*dataclass* in `tickets.py`

Keeps tickets in a dict; idempotency keys prevent duplicates on retries.

**Create:** `InMemoryTicketDesk(tickets: dict[str, tuple[str, str]] = field(default_factory=dict), _by_key: dict[str, str] = field(default_factory=dict))`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `open_ticket` | method | `open_ticket(subject: str, body: str, idempotency_key: str) -> str` | Open a ticket, or return the existing one for a repeated key. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `tool_param` | `anthropic_chat.py` | `tool_param(spec: ToolSpec) -> dict[str, object]` | A strict tool definition: the API rejects inputs that break the schema. |
| `translate_error` | `anthropic_chat.py` | `translate_error(exc: anthropic.APIError) -> LLMError` | Transient errors may go to a fallback model; permanent ones must not. |
| `to_wire` | `anthropic_chat.py` | `to_wire(message: Message) -> dict[str, object]` | One domain message as a Messages API message. |
| `assistant_content` | `anthropic_chat.py` | `assistant_content(message: Message) -> list[object]` | Claude's own blocks unchanged when we have them, else rebuilt from the domain. |
| `tool_result_block` | `anthropic_chat.py` | `tool_result_block(result: ToolResult) -> dict[str, object]` | A tool result block; ``is_error`` lets the model recover. |
| `to_response` | `anthropic_chat.py` | `to_response(response: BetaMessage) -> ChatResponse` | Domain reply from an API message. Unknown block types are kept, not read. |
| `fallback_model` | `anthropic_chat.py` | `fallback_model(response: BetaMessage) -> str \| None` | The fallback model that served the reply, if a server-side fallback happened. |
| `load_markdown` | `documents.py` | `load_markdown(directory: Path, tenant: str = 'public') -> list[Document]` | One ``Document`` per ``*.md`` file; the first ``# heading`` is the title. |
| `tokenize` | `retrieval.py` | `tokenize(text: str) -> list[str]` | Lower-case word tokens without stop words, plurals folded ("refunds" -> "refund"). |
| `fold_plural` | `retrieval.py` | `fold_plural(token: str) -> str` | Crude stemming that is good enough for English help-center text. |
| `cosine` | `retrieval.py` | `cosine(a: Vector, b: Vector) -> float` | Cosine similarity of two equal-length vectors. |
| `reciprocal_rank_fusion` | `retrieval.py` | `reciprocal_rank_fusion(rankings: Sequence[Sequence[ScoredChunk]], k: int) -> list[ScoredChunk]` | Merge rankings: score = sum of 1 / (k + rank) over the lists a chunk appears in. |
| `setup_telemetry` | `telemetry.py` | `setup_telemetry(service: str, exporter: Exporter) -> Telemetry` | Create and register global providers. Call once, before the first LLM call. |
<!-- pycraft:end api -->

## How it works

How a failure flows through the stack: the SDK retries transient errors;
`AnthropicChatModel.translate_error` turns the final error into
`LLMUnavailableError` (may fall back) or `LLMRequestError` (must not);
`InstrumentedChatModel` records it; the breaker counts it; the fallback
chain moves to the next model.

```mermaid
flowchart TD
    request(["FallbackChatModel.complete(request)"]) --> breaker{"breaker state"}
    breaker -- open --> skip["CircuitOpenError: skip instantly"]
    breaker -- closed or half-open --> instrumented["InstrumentedChatModel: span + metrics"]
    instrumented --> sdk["AnthropicChatModel: SDK call, retries inside"]
    sdk -- ok --> response["ChatResponse; server fallback noted in usage.iterations"]
    sdk -- timeout, 429, 5xx --> unavailable["LLMUnavailableError: breaker counts it"]
    sdk -- 400, 401, 403, 404 --> permanent["LLMRequestError: raised to the caller"]
    skip --> next{"another model left?"}
    unavailable --> next
    next -- yes --> breaker
    next -- no --> allfailed(["LLMUnavailableError: caller degrades"])
    response --> done(["first successful reply"])
```

### Scenarios

**Circuit breaker lifecycle.**

```mermaid
stateDiagram-v2
    [*] --> closed
    closed --> open: failure_threshold transient failures in a row
    open --> half_open: reset_seconds elapsed
    half_open --> closed: trial call succeeds
    half_open --> open: trial call fails
    closed --> closed: success resets the count
```

**Primary model down, fallback answers.**

```mermaid
sequenceDiagram
    participant UC as AnswerQuestion
    participant Chain as FallbackChatModel
    participant Opus as breaker + claude-opus-5-5
    participant Sonnet as breaker + claude-sonnet-5-5
    UC->>Chain: complete(request)
    Chain->>Opus: complete(request)
    Opus-->>Chain: LLMUnavailableError (after SDK retries)
    Chain->>Sonnet: complete(request)
    Sonnet-->>Chain: ChatResponse
    Chain->>Chain: fallback_used = true, span event llm.fallback
    Chain-->>UC: ChatResponse
```

**Hybrid retrieval.**

```mermaid
sequenceDiagram
    participant UC as AnswerQuestion
    participant H as HybridRetriever
    participant E as HashingEmbedder
    participant V as InMemoryVectorStore
    participant B as BM25Index
    UC->>H: retrieve(query, k, tenant)
    H->>E: embed([query])
    H->>V: search(vector, 20, tenant)
    V-->>H: candidates, keep cosine >= min_similarity
    H->>B: search(query, 20, tenant)
    B-->>H: candidates, keep BM25 >= min_keyword_score
    H->>H: reciprocal_rank_fusion(), top k
    H-->>UC: chunks, or [] when nothing is relevant
```

**Refusal.** `stop_reason == "refusal"` becomes `StopReason.REFUSAL` with
`refusal_category`; with server-side fallbacks on, Claude may already have
retried on a fallback model, which `fallback_model()` reads from
`usage.iterations`.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `support_assistant.application`, `support_assistant.domain`

**Used by:** `support_assistant`

**Third-party libraries:** `anthropic`, `opentelemetry`

```mermaid
flowchart LR
    support_assistant_infrastructure["support_assistant.infrastructure"]:::current
    support_assistant_infrastructure --> support_assistant_application["support_assistant.application"]
    support_assistant_infrastructure --> support_assistant_domain["support_assistant.domain"]
    support_assistant["support_assistant"] --> support_assistant_infrastructure
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

Resilience works with any `ChatModel`; here with a model that always fails
and the offline model as the fallback:

```python
import time

from support_assistant.domain.errors import LLMUnavailableError
from support_assistant.domain.models import ChatRequest, ChatResponse, Message, Role
from support_assistant.infrastructure.offline_chat import ExtractiveChatModel
from support_assistant.infrastructure.resilience import (
    BreakerPolicy,
    CircuitBreakerChatModel,
    FallbackChatModel,
)


class DownModel:
    name = "down"

    def complete(self, request: ChatRequest) -> ChatResponse:
        raise LLMUnavailableError("timeout")


primary = CircuitBreakerChatModel(DownModel(), time.monotonic, BreakerPolicy(failure_threshold=2))
chain = FallbackChatModel([primary, ExtractiveChatModel()])
request = ChatRequest(system="", messages=(Message(Role.USER, "hello"),))
for _ in range(3):
    reply = chain.complete(request)
print(reply.fallback_used, primary.state)  # True open
```
