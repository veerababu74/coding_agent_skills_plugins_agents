# `support_assistant.domain`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The vocabulary of the assistant in plain Python: no SDK, no web framework,
no OpenTelemetry (import-linter enforces this). The application and the
adapters speak these types, so switching LLM provider or vector store never
changes business code.

- **Chat models** (`models.py`): `Message`, `ToolCall`, `ToolResult`,
  `ToolSpec`, `ChatRequest`, `ChatResponse`, `Usage` and `StopReason`
  describe one model call independently of any provider. `Message.provider_state`
  carries the provider's raw blocks so they can be replayed unchanged.
- **RAG**: `Document` is split into `Chunk`s (each with a tenant), search
  returns `ScoredChunk`s, and the result is an `Answer` with `Citation`s and
  an `AnswerStatus` (answered, no_context, refused, degraded, truncated) that
  tells clients how to present it.
- **Errors** (`errors.py`): `LLMUnavailableError` (transient: timeouts, 5xx,
  overload, open circuit) may be retried on another model;
  `LLMRequestError` (permanent: bad request, auth) must not, because every
  model would fail the same way.
- **Ports** (`ports.py`): `ChatModel`, `Embedder`, `VectorStore`,
  `KeywordIndex`, `Retriever`, `Tool`, `TicketDesk` and the
  `MonotonicClock` callable type.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Pure domain: chat and RAG models, answer types, errors and the ports adapters implement. |
| `errors.py` | Domain errors. Adapters translate provider exceptions into these. |
| `models.py` | Provider-neutral value objects for chat, retrieval and answers. |
| `ports.py` | Ports: the interfaces the application depends on. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class AssistantError {
        <<exception>>
    }
    class LLMError {
        <<exception>>
    }
    class LLMUnavailableError {
        <<exception>>
    }
    class CircuitOpenError {
        <<exception>>
    }
    class LLMRequestError {
        <<exception>>
    }
    class BudgetExceededError {
        <<exception>>
    }
    class Role {
        <<enumeration>>
        +USER
        +ASSISTANT
    }
    class StopReason {
        <<enumeration>>
        +END_TURN
        +MAX_TOKENS
        +TOOL_USE
        +REFUSAL
        +OTHER
    }
    class ToolCall {
        <<dataclass>>
        +id: str
        +name: str
        +arguments: Mapping
    }
    class ToolResult {
        <<dataclass>>
        +call_id: str
        +content: str
        +is_error: bool
    }
    class Message {
        <<dataclass>>
        +role: Role
        +text: str
        +tool_calls: tuple
        +tool_results: tuple
        +provider_state: tuple
    }
    class ToolSpec {
        <<dataclass>>
        +name: str
        +description: str
        +input_schema: Mapping
    }
    class ChatRequest {
        <<dataclass>>
        +system: str
        +messages: tuple
        +max_tokens: int
        +tools: tuple
    }
    class Usage {
        <<dataclass>>
        +input_tokens: int
        +output_tokens: int
        +total_tokens: int
    }
    class ChatResponse {
        <<dataclass>>
        +message: Message
        +stop_reason: StopReason
        +model: str
        +usage: Usage
        +refusal_category: str
        +fallback_used: bool
        +text: str
    }
    class Document {
        <<dataclass>>
        +id: str
        +title: str
        +text: str
        +tenant: str
    }
    class Chunk {
        <<dataclass>>
        +id: str
        +document_id: str
        +title: str
        +text: str
        +tenant: str
    }
    class ScoredChunk {
        <<dataclass>>
        +chunk: Chunk
        +score: float
    }
    class AnswerStatus {
        <<enumeration>>
        +ANSWERED
        +NO_CONTEXT
        +REFUSED
        +DEGRADED
        +TRUNCATED
    }
    class Citation {
        <<dataclass>>
        +chunk_id: str
        +document_id: str
        +title: str
    }
    class Answer {
        <<dataclass>>
        +text: str
        +status: AnswerStatus
        +citations: tuple
        +model: str
        +fallback_used: bool
        +usage: Usage
    }
    class ChatModel {
        <<interface>>
        +name: str
        +complete(request) ChatResponse
    }
    class Embedder {
        <<interface>>
        +embed(texts) list
    }
    class VectorStore {
        <<interface>>
        +upsert(chunks, vectors) None
        +search(vector, k, tenant) list~ScoredChunk~
    }
    class KeywordIndex {
        <<interface>>
        +upsert(chunks) None
        +search(query, k, tenant) list~ScoredChunk~
    }
    class Retriever {
        <<interface>>
        +retrieve(query, k, tenant) list~ScoredChunk~
    }
    class Tool {
        <<interface>>
        +run(arguments) str
    }
    class TicketDesk {
        <<interface>>
        +open_ticket(subject, body, idempotency_key) str
    }
    Answer --> AnswerStatus : status
    Answer --> Citation : citations
    Answer --> Usage : usage
    AssistantError <|-- BudgetExceededError
    AssistantError <|-- LLMError
    ChatModel <|.. AnthropicChatModel
    ChatModel <|.. CircuitBreakerChatModel
    ChatModel <|.. ExtractiveChatModel
    ChatModel <|.. FallbackChatModel
    ChatModel <|.. InstrumentedChatModel
    ChatRequest --> Message : messages
    ChatRequest --> ToolSpec : tools
    ChatResponse --> Message : message
    ChatResponse --> StopReason : stop_reason
    ChatResponse --> Usage : usage
    Embedder <|.. HashingEmbedder
    KeywordIndex <|.. BM25Index
    LLMError <|-- LLMRequestError
    LLMError <|-- LLMUnavailableError
    LLMUnavailableError <|-- CircuitOpenError
    Message --> Role : role
    Message --> ToolCall : tool_calls
    Message --> ToolResult : tool_results
    Retriever <|.. HybridRetriever
    ScoredChunk --> Chunk : chunk
    TicketDesk <|.. InMemoryTicketDesk
    Tool <|.. OpenSupportTicket
    Tool <|.. SearchKnowledgeBase
    VectorStore <|.. InMemoryVectorStore
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `AssistantError`

*exception* in `errors.py` · bases: `Exception`

Base class for every error this package raises on purpose.

**Create:** `AssistantError()`

### `LLMError`

*exception* in `errors.py` · bases: `AssistantError`

A chat model call failed.

**Create:** `LLMError()`

### `LLMUnavailableError`

*exception* in `errors.py` · bases: `LLMError`

Transient failure: rate limit, overload, 5xx, timeout or network.

**Create:** `LLMUnavailableError()`

### `CircuitOpenError`

*exception* in `errors.py` · bases: `LLMUnavailableError`

The circuit breaker is open: we skip the call without touching the network.

**Create:** `CircuitOpenError()`

### `LLMRequestError`

*exception* in `errors.py` · bases: `LLMError`

Permanent failure: bad request, bad credentials, missing permission.

**Create:** `LLMRequestError()`

### `BudgetExceededError`

*exception* in `errors.py` · bases: `AssistantError`

A token, cost, step or time budget ran out.

**Create:** `BudgetExceededError()`

### `Role`

*enum* in `models.py` · bases: `StrEnum`

Who wrote a message.

**Values:** `USER`, `ASSISTANT`

### `StopReason`

*enum* in `models.py` · bases: `StrEnum`

Why the model stopped. Always check it before trusting the text.

**Values:** `END_TURN`, `MAX_TOKENS`, `TOOL_USE`, `REFUSAL`, `OTHER`

### `ToolCall`

*dataclass* in `models.py`

The model asking to run a tool.

**Create:** `ToolCall(id: str, name: str, arguments: Mapping[str, object])`

### `ToolResult`

*dataclass* in `models.py`

The outcome of a tool call, sent back to the model.

**Create:** `ToolResult(call_id: str, content: str, is_error: bool = False)`

### `Message`

*dataclass* in `models.py`

One conversation turn.

**Create:** `Message(role: Role, text: str = '', tool_calls: tuple[ToolCall, ...] = (), tool_results: tuple[ToolResult, ...] = (), provider_state: tuple[object, ...] = ())`

### `ToolSpec`

*dataclass* in `models.py`

What the model is told about a tool.

**Create:** `ToolSpec(name: str, description: str, input_schema: Mapping[str, object])`

### `ChatRequest`

*dataclass* in `models.py`

Everything a chat model needs for one call.

**Create:** `ChatRequest(system: str, messages: tuple[Message, ...], max_tokens: int = 2048, tools: tuple[ToolSpec, ...] = ())`

### `Usage`

*dataclass* in `models.py`

Tokens billed for a call.

**Create:** `Usage(input_tokens: int = 0, output_tokens: int = 0)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `total_tokens` | property | `total_tokens() -> int` | Input plus output tokens. |

### `ChatResponse`

*dataclass* in `models.py`

A model's reply, already validated by the adapter.

**Create:** `ChatResponse(message: Message, stop_reason: StopReason, model: str, usage: Usage = field(default_factory=Usage), refusal_category: str | None = None, fallback_used: bool = False)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `text` | property | `text() -> str` | The reply text. |

### `Document`

*dataclass* in `models.py`

A source document before chunking.

**Create:** `Document(id: str, title: str, text: str, tenant: str = 'public')`

### `Chunk`

*dataclass* in `models.py`

A retrievable piece of a document. ``tenant`` keeps customers' data apart.

**Create:** `Chunk(id: str, document_id: str, title: str, text: str, tenant: str = 'public')`

### `ScoredChunk`

*dataclass* in `models.py`

A chunk with its retrieval score (higher is better).

**Create:** `ScoredChunk(chunk: Chunk, score: float)`

### `AnswerStatus`

*enum* in `models.py` · bases: `StrEnum`

How an answer was produced, so callers and dashboards can tell them apart.

**Values:** `ANSWERED`, `NO_CONTEXT`, `REFUSED`, `DEGRADED`, `TRUNCATED`

### `Citation`

*dataclass* in `models.py`

A source the answer relies on.

**Create:** `Citation(chunk_id: str, document_id: str, title: str)`

### `Answer`

*dataclass* in `models.py`

What the assistant returns to a user.

**Create:** `Answer(text: str, status: AnswerStatus, citations: tuple[Citation, ...] = (), model: str | None = None, fallback_used: bool = False, usage: Usage = field(default_factory=Usage))`

### `ChatModel`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Anything that turns a ``ChatRequest`` into a ``ChatResponse``.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `name` | property | `name() -> str` | A label for logs and metrics, usually the model id. |
| `complete` | method | `complete(request: ChatRequest) -> ChatResponse` | Send one request and return the validated reply. |

### `Embedder`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Turns text into vectors. The same embedder must index and query.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `embed` | method | `embed(texts: Sequence[str]) -> list[list[float]]` | Embed each text. |

### `VectorStore`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Stores chunk vectors and finds the nearest ones.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `upsert` | method | `upsert(chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None` | Insert or replace chunks by id (re-indexing is idempotent). |
| `search` | method | `search(vector: Vector, k: int, tenant: str) -> list[ScoredChunk]` | Return up to ``k`` chunks of ``tenant`` by cosine similarity. |

### `KeywordIndex`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Lexical search (BM25). Finds exact terms, ids and codes vectors miss.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `upsert` | method | `upsert(chunks: Sequence[Chunk]) -> None` | Insert or replace chunks by id. |
| `search` | method | `search(query: str, k: int, tenant: str) -> list[ScoredChunk]` | Return up to ``k`` chunks of ``tenant`` that share terms with ``query``. |

### `Retriever`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Finds the chunks most relevant to a question.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `retrieve` | method | `retrieve(query: str, k: int, tenant: str) -> list[ScoredChunk]` | Return up to ``k`` relevant chunks; empty when nothing is relevant. |

### `Tool`

*Protocol (port)* in `ports.py` · bases: `Protocol`

A capability the agent can call.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `run` | method | `run(arguments: Mapping[str, object]) -> str` | Execute the tool and return text for the model. |

### `TicketDesk`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Where support tickets go (Zendesk, Jira, a database...).

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `open_ticket` | method | `open_ticket(subject: str, body: str, idempotency_key: str) -> str` | Open a ticket and return its id; the same key never opens two tickets. |
<!-- pycraft:end api -->

## How it works

The domain has no behaviour beyond small value objects; what matters is how
the types travel through a request.

```mermaid
flowchart LR
    question(["question"]) --> retriever["Retriever.retrieve()"]
    retriever --> scored["list of ScoredChunk"]
    scored --> request["ChatRequest(system, messages, max_tokens, tools)"]
    request --> model["ChatModel.complete()"]
    model --> response["ChatResponse(message, stop_reason, model, usage)"]
    response --> answer(["Answer(text, status, citations)"])
    model -. transient failure .-> unavailable["LLMUnavailableError"]
    model -. permanent failure .-> requesterr["LLMRequestError"]
```

### Scenarios

**Which error goes where.**

```mermaid
sequenceDiagram
    participant Adapter as ChatModel adapter
    participant Chain as FallbackChatModel
    participant API as HTTP API
    alt timeout, 429, 5xx or open circuit
        Adapter-->>Chain: LLMUnavailableError
        Chain->>Chain: try the next model
    else 400, 401, 403, 404
        Adapter-->>API: LLMRequestError
        API-->>API: 502 problem+json, nothing leaked
    end
```

**Tool-use turn.** The model's `Message` holds `ToolCall`s; the agent
answers with one user `Message` carrying a `ToolResult` per call, with
`is_error=True` when the tool failed, so the model can recover.

```mermaid
stateDiagram-v2
    [*] --> UserMessage
    UserMessage --> AssistantMessage: ChatModel.complete
    AssistantMessage --> ToolResults: stop_reason tool_use
    ToolResults --> AssistantMessage: ChatModel.complete
    AssistantMessage --> [*]: end_turn, refusal or max_tokens
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** nothing else in this project

**Used by:** `support_assistant`, `support_assistant.application`, `support_assistant.evaluation`, `support_assistant.infrastructure`, `support_assistant.interfaces`, `support_assistant.interfaces.api`

**Third-party libraries:** none

```mermaid
flowchart LR
    support_assistant_domain["support_assistant.domain"]:::current
    support_assistant["support_assistant"] --> support_assistant_domain
    support_assistant_application["support_assistant.application"] --> support_assistant_domain
    support_assistant_evaluation["support_assistant.evaluation"] --> support_assistant_domain
    support_assistant_infrastructure["support_assistant.infrastructure"] --> support_assistant_domain
    support_assistant_interfaces["support_assistant.interfaces"] --> support_assistant_domain
    support_assistant_interfaces_api["support_assistant.interfaces.api"] --> support_assistant_domain
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from support_assistant.domain.models import (
    Answer,
    AnswerStatus,
    ChatRequest,
    Message,
    Role,
    ToolResult,
    Usage,
)

request = ChatRequest(system="You answer billing questions.", messages=(Message(Role.USER, "Hi"),))
print(request.max_tokens)  # default budget for one reply

error = ToolResult("call-1", "Invalid arguments", is_error=True)
failed = Message(Role.USER, tool_results=(error,))
print(failed.tool_results[0].is_error)  # True

total = Usage(100, 20) + Usage(50, 10)
print(total.total_tokens)  # 180
print(Answer("I don't know.", AnswerStatus.NO_CONTEXT).status)  # no_context
```
