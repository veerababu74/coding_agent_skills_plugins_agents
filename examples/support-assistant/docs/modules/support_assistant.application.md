# `support_assistant.application`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The use cases. They depend only on domain ports, never on the Anthropic SDK
or FastAPI, so they run unchanged against Claude, the offline model or test
fakes.

- `AnswerQuestion` (RAG): retrieve the tenant's relevant chunks, ask the
  model for an answer grounded in them, check `stop_reason` before reading
  the text, keep only citations that point at retrieved chunks.
- `IngestDocuments` with `ParagraphChunker`: split documents into
  paragraph-packed chunks and index them in both the vector store and the
  keyword index, in batches.
- `SupportAgent`: a bounded tool-use loop with hard limits
  (`AgentLimits`: steps, tokens, wall time, tool output size), approval for
  side-effect tools (`Approver`, default `DenyAll`), and an `AgentResult`
  whose `AgentStatus` says how the run ended.
- Tools (`tools.py`): `SearchKnowledgeBase` (read-only) and
  `OpenSupportTicket` (side effect: needs approval, idempotent through a
  hash of subject and body).
- `prompts.py`: versioned `PromptTemplate`s; questions and documents are
  escaped into `<question>` and `<documents>` tags in the user message, never
  into the system prompt.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Use cases: answer a question (RAG), ingest documents, run the support agent. |
| `agent.py` | A bounded tool-using agent. |
| `answer_question.py` | Use case: answer a question from the knowledge base, with citations (RAG). |
| `ingest.py` | Use case: chunk, embed and index documents. |
| `prompts.py` | Versioned prompt templates. |
| `tools.py` | Tools the support agent can call. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class AgentStatus {
        <<enumeration>>
        +COMPLETED
        +REFUSED
        +TRUNCATED
        +STEP_LIMIT
        +BUDGET_LIMIT
        +TIME_LIMIT
    }
    class AgentLimits {
        <<dataclass>>
        +max_steps: int
        +max_total_tokens: int
        +max_seconds: float
        +max_tool_output_chars: int
        +max_tokens_per_step: int
    }
    class AgentResult {
        <<dataclass>>
        +text: str
        +status: AgentStatus
        +steps: int
        +usage: Usage
        +tool_calls: tuple
    }
    class Approver {
        <<interface>>
        +approve(call) bool
    }
    class DenyAll {
        +approve(call) bool
    }
    class SupportAgent {
        +run(task) AgentResult
    }
    class AnswerConfig {
        <<dataclass>>
        +top_k: int
        +max_tokens: int
        +max_question_chars: int
        +prompt: PromptTemplate
    }
    class AnswerQuestion {
        +execute(question, tenant) Answer
    }
    class ParagraphChunker {
        <<dataclass>>
        +max_chars: int
        +split(document) list~Chunk~
    }
    class IngestDocuments {
        +execute(documents, batch_size) int
    }
    class PromptTemplate {
        <<dataclass>>
        +name: str
        +version: str
        +system: str
    }
    class SearchKnowledgeBase {
        +run(arguments) str
    }
    class OpenSupportTicket {
        +run(arguments) str
    }
    AgentResult --> AgentStatus : status
    AgentResult --> Usage : usage
    AnswerConfig --> PromptTemplate : prompt
    AnswerQuestion --> AnswerConfig : config
    AnswerQuestion --> ChatModel : model
    AnswerQuestion --> Retriever : retriever
    Approver <|.. ConsoleApprover
    Approver <|.. DenyAll
    IngestDocuments --> Embedder : embedder
    IngestDocuments --> KeywordIndex : keywords
    IngestDocuments --> ParagraphChunker : chunker
    IngestDocuments --> VectorStore : vectors
    OpenSupportTicket --> TicketDesk : desk
    SearchKnowledgeBase --> Retriever : retriever
    SupportAgent --> AgentLimits : limits
    SupportAgent --> Approver : approver
    SupportAgent --> ChatModel : model
    SupportAgent --> Tool : tools
    Tool <|.. OpenSupportTicket
    Tool <|.. SearchKnowledgeBase
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `AgentStatus`

*enum* in `agent.py` · bases: `StrEnum`

How a run ended.

**Values:** `COMPLETED`, `REFUSED`, `TRUNCATED`, `STEP_LIMIT`, `BUDGET_LIMIT`, `TIME_LIMIT`

### `AgentLimits`

*dataclass* in `agent.py`

Hard stops. Pick them from evals: generous enough for real tasks, no more.

**Create:** `AgentLimits(max_steps: int = 8, max_total_tokens: int = 60000, max_seconds: float = 120.0, max_tool_output_chars: int = 4000, max_tokens_per_step: int = 2048)`

### `AgentResult`

*dataclass* in `agent.py`

The final answer plus what it took to get there.

**Create:** `AgentResult(text: str, status: AgentStatus, steps: int, usage: Usage, tool_calls: tuple[str, ...] = field(default=()))`

### `Approver`

*Protocol (port)* in `agent.py` · bases: `Protocol`

Decides whether a tool with side effects may run.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `approve` | method | `approve(call: ToolCall) -> bool` | Return True to run ``call``. |

### `DenyAll`

*class* in `agent.py`

Safe default: nothing with side effects runs without an explicit approver.

**Create:** `DenyAll()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `approve` | method | `approve(call: ToolCall) -> bool` | Always deny. |

### `SupportAgent`

*class* in `agent.py`

Runs the model-tool loop until the model finishes or a limit is hit.

**Create:** `SupportAgent(model: ChatModel, tools: Sequence[Tool], clock: MonotonicClock, approver: Approver | None = None, limits: AgentLimits | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `run` | method | `run(task: str) -> AgentResult` | Work on ``task`` and return the final answer. |

### `AnswerConfig`

*dataclass* in `answer_question.py`

Tuning knobs, set from ``Settings`` in the composition root.

**Create:** `AnswerConfig(top_k: int = 4, max_tokens: int = 1024, max_question_chars: int = 2000, prompt: PromptTemplate = ANSWER_PROMPT)`

### `AnswerQuestion`

*class* in `answer_question.py`

Retrieve, then generate a grounded answer with citations.

**Create:** `AnswerQuestion(retriever: Retriever, model: ChatModel, config: AnswerConfig | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `execute` | method | `execute(question: str, tenant: str = 'public') -> Answer` | Answer ``question`` using only ``tenant``'s documents. |

### `ParagraphChunker`

*dataclass* in `ingest.py`

Packs whole paragraphs into chunks of at most ``max_chars``.

**Create:** `ParagraphChunker(max_chars: int = 800)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `split` | method | `split(document: Document) -> list[Chunk]` | Return the document's chunks in order. |

### `IngestDocuments`

*class* in `ingest.py`

Index documents into both the vector store and the keyword index.

**Create:** `IngestDocuments(embedder: Embedder, vectors: VectorStore, keywords: KeywordIndex, chunker: ParagraphChunker | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `execute` | method | `execute(documents: Sequence[Document], batch_size: int = 64) -> int` | Index ``documents`` and return the number of chunks written. |

### `PromptTemplate`

*dataclass* in `prompts.py`

A named, versioned system prompt.

**Create:** `PromptTemplate(name: str, version: str, system: str)`

### `SearchKnowledgeBase`

*class* in `tools.py`

Read-only search over the help center.

**Create:** `SearchKnowledgeBase(retriever: Retriever, tenant: str = 'public', k: int = 3)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `run` | method | `run(arguments: Mapping[str, object]) -> str` | Return the passages, or a clear 'no results' message. |

### `OpenSupportTicket`

*class* in `tools.py`

Hands the conversation to a human. Has a side effect, so it needs approval.

**Create:** `OpenSupportTicket(desk: TicketDesk)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `run` | method | `run(arguments: Mapping[str, object]) -> str` | Open the ticket; a retried call returns the same ticket id. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `final_status` | `agent.py` | `final_status(response: ChatResponse) -> AgentStatus` | Status for a reply that did not ask for tools. |
| `to_answer` | `answer_question.py` | `to_answer(response: ChatResponse, chunks: Sequence[ScoredChunk]) -> Answer` | Turn a model reply into an ``Answer``, checking ``stop_reason`` first. |
| `answer_status` | `answer_question.py` | `answer_status(stop_reason: StopReason, text: str) -> AnswerStatus` | Classify a reply. Refusal wins over everything; empty text means no answer. |
| `cited` | `answer_question.py` | `cited(text: str, chunks: Sequence[ScoredChunk]) -> tuple[Citation, ...]` | Citations the text actually uses; invented numbers are dropped. |
| `to_citation` | `answer_question.py` | `to_citation(item: ScoredChunk) -> Citation` | Citation for one retrieved chunk. |
| `degraded_answer` | `answer_question.py` | `degraded_answer(chunks: Sequence[ScoredChunk]) -> Answer` | Best-effort answer without a model: the top passages, clearly labelled. |
| `paragraphs` | `ingest.py` | `paragraphs(text: str) -> list[str]` | Non-empty paragraphs, whitespace trimmed. |
| `render_documents` | `prompts.py` | `render_documents(chunks: Sequence[ScoredChunk]) -> str` | Number the chunks so the model can cite them as [1], [2], ... |
| `render_question` | `prompts.py` | `render_question(question: str, chunks: Sequence[ScoredChunk]) -> str` | Build the user message: documents first, the question last. |
| `required_text` | `tools.py` | `required_text(arguments: Mapping[str, object], key: str, limit: int) -> str` | Return a non-empty string argument no longer than ``limit``. |
<!-- pycraft:end api -->

## How it works

`AnswerQuestion.execute` handles each failure explicitly, in this order:

```mermaid
flowchart TD
    q(["execute(question, tenant)"]) --> valid{"non-empty and under max_question_chars?"}
    valid -- no --> verr["ValueError"]
    valid -- yes --> retrieve["Retriever.retrieve(question, top_k, tenant)"]
    retrieve --> any{"any relevant chunk?"}
    any -- no --> nocontext(["NO_CONTEXT: no model call"])
    any -- yes --> generate["ChatModel.complete(ChatRequest)"]
    generate -- LLMUnavailableError --> degraded(["DEGRADED: top passages, labelled"])
    generate --> stop{"stop_reason and text"}
    stop -- refusal --> refused(["REFUSED: polite canned text"])
    stop -- NOT_IN_DOCUMENTS or empty --> nocontext2(["NO_CONTEXT"])
    stop -- max_tokens --> truncated(["TRUNCATED: text kept, marked"])
    stop -- end_turn --> answered(["ANSWERED with checked citations"])
```

### Scenarios

**Answered with citations.**

```mermaid
sequenceDiagram
    participant Caller as API, CLI or EvalRunner
    participant UC as AnswerQuestion
    participant R as Retriever
    participant M as ChatModel
    Caller->>UC: execute("How long does a refund take?")
    UC->>R: retrieve(question, 4, "public")
    R-->>UC: 3 ScoredChunks
    UC->>M: complete(system=ANSWER_PROMPT, user=documents + question)
    M-->>UC: "Refunds take 5 business days [1]." end_turn
    UC->>UC: cited(): keep [1], drop numbers that match no chunk
    UC-->>Caller: Answer(status=answered, citations=[refunds])
```

**Nothing relevant, or every model down.**

```mermaid
sequenceDiagram
    participant Caller
    participant UC as AnswerQuestion
    participant R as Retriever
    participant M as ChatModel chain
    Caller->>UC: execute(question)
    UC->>R: retrieve(...)
    alt no chunk passes the relevance floors
        R-->>UC: []
        UC-->>Caller: NO_CONTEXT, the model is not called
    else chunks found but every model unavailable
        R-->>UC: chunks
        UC->>M: complete(request)
        M-->>UC: LLMUnavailableError
        UC-->>Caller: DEGRADED answer listing the passages
    end
```

**Agent loop with limits and approval.**

```mermaid
sequenceDiagram
    participant User
    participant Agent as SupportAgent
    participant M as ChatModel
    participant Search as SearchKnowledgeBase
    participant Ticket as OpenSupportTicket
    participant Approver
    User->>Agent: run("I was charged twice, I want a person")
    loop at most max_steps
        Agent->>M: complete(messages, tools)
        M-->>Agent: tool_use search_knowledge_base
        Agent->>Search: run({"query": "charged twice"})
        Search-->>Agent: passages
        Agent->>M: complete(messages + tool results)
        M-->>Agent: tool_use open_support_ticket
        Agent->>Approver: approve(call)
        alt approved
            Approver-->>Agent: true
            Agent->>Ticket: run(subject, body)
            Ticket-->>Agent: Opened ticket T-1
        else denied
            Approver-->>Agent: false
            Agent->>Agent: ToolResult is_error "not approved"
        end
        break tokens or time limit reached
            Agent-->>User: AgentResult(status=budget_limit or time_limit)
        end
    end
    Agent-->>User: AgentResult(status=completed, text, tool_calls)
```

Tool failures never crash the loop: an unknown tool, invalid arguments
(`ValueError`) or a crash become `is_error` results the model can react to.
Running out of steps returns `step_limit`.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `support_assistant.domain`

**Used by:** `support_assistant`, `support_assistant.evaluation`, `support_assistant.infrastructure`, `support_assistant.interfaces.api`

**Third-party libraries:** `opentelemetry`

```mermaid
flowchart LR
    support_assistant_application["support_assistant.application"]:::current
    support_assistant_application --> support_assistant_domain["support_assistant.domain"]
    support_assistant["support_assistant"] --> support_assistant_application
    support_assistant_evaluation["support_assistant.evaluation"] --> support_assistant_application
    support_assistant_infrastructure["support_assistant.infrastructure"] --> support_assistant_application
    support_assistant_interfaces_api["support_assistant.interfaces.api"] --> support_assistant_application
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from support_assistant.bootstrap import build_container
from support_assistant.config import Settings

container = build_container(Settings())  # offline model, bundled docs

answer = container.answer_question.execute("How long does a refund take?")
print(answer.status, [c.document_id for c in answer.citations])  # answered ['refunds']

out_of_scope = container.answer_question.execute("What is the capital of France?")
print(out_of_scope.status)  # no_context

result = container.agent().run("How much does express shipping cost?")
print(result.status, result.steps)  # completed 1
```

Approve side effects explicitly; the default `DenyAll` refuses them:

```python
from support_assistant.application.agent import Approver
from support_assistant.domain.models import ToolCall


class ApproveTickets:
    def approve(self, call: ToolCall) -> bool:
        return call.name == "open_support_ticket"


approver: Approver = ApproveTickets()
```
