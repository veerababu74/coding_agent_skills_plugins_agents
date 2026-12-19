# `ticket_triage.infrastructure`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

One adapter per agent framework, all implementing the same `Triager` port,
plus what they share. An import contract keeps the three framework modules
independent: delete one and the others still build.

| Module | Framework | Use it when | Production features shown |
|---|---|---|---|
| `langchain_agent.py` | LangChain 1.x `create_agent` | The model should decide which tools to call | Middleware: PII redaction, retry with `on_failure="error"`, model fallback, model and tool call limits |
| `langgraph_workflow.py` | LangGraph 1.x `StateGraph` | You decide the steps; you need durable state or a human step | JSON-safe `TypedDict` state, `RetryPolicy` on transient errors, checkpointer per ticket thread, `interrupt` and `Command(resume=...)` |
| `adk_agent.py` | Google ADK 2.x `LlmAgent` + `Runner` | You are on Google's agent stack (Gemini, Vertex AI Agent Engine) | `output_schema` + `output_key`, `retry_config`, `timeout`, session service |
| `schemas.py` | Pydantic v2 | Always: the structured-output contract | `extra="forbid"`, field descriptions for the model, normalising validator, `parse_triage` at the boundary |
| `rules.py` | none | Fallback and offline default | Deterministic, never raises |
| `orders.py` | none | Tool data source | Port behind the `lookup_order` tool |

Every adapter catches framework errors at one place and raises
`TriageUnavailableError` with the cause chained, and validates model output
with `parse_triage`, so a malformed answer is a fallback, not a crash.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Adapters: one per agent framework, plus the rules fallback and the order system. |
| `adk_agent.py` | Triage with a Google ADK ``LlmAgent`` run by a ``Runner``. |
| `langchain_agent.py` | Triage with a LangChain 1.x agent: ``create_agent`` plus middleware. |
| `langgraph_workflow.py` | Triage as an explicit LangGraph workflow, with a human review step. |
| `orders.py` | Order system adapter. In-memory here; a real one would call the order service. |
| `rules.py` | Deterministic keyword triager: the fallback when every model is unavailable. |
| `schemas.py` | The structured-output contract every framework fills: a Pydantic v2 model. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class AdkTriager {
        +triage(ticket) Triage
    }
    class LangChainTriager {
        +triage(ticket) Triage
    }
    class TriageState {
        +subject: str
        +body: str
        +triage: dict
        +review: str
    }
    class LangGraphTriager {
        +triage(ticket) Triage
        +resume(ticket, approved) Triage
    }
    class InMemoryOrderLookup {
        +status(order_id) str
    }
    class KeywordTriager {
        +triage(ticket) Triage
    }
    class TriageOutput {
        +category: Category
        +priority: Priority
        +summary: Summary
        +order_id: str
        +normalise_order_id(value) object
        +to_domain(ticket, decided_by) Triage
    }
    LangGraphTriager --> TriageState : graph
    OrderLookup <|.. InMemoryOrderLookup
    TriageOutput --> Category : category
    TriageOutput --> Priority : priority
    Triager <|.. AdkTriager
    Triager <|.. KeywordTriager
    Triager <|.. LangChainTriager
    Triager <|.. LangGraphTriager
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `AdkTriager`

*class* in `adk_agent.py`

``Triager`` port on an ADK runner; one session per ticket.

**Create:** `AdkTriager(runner: Runner, sessions: BaseSessionService)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `triage` | async method | `triage(ticket: Ticket) -> Triage` | Run the agent and read its validated output from session state. |

### `LangChainTriager`

*class* in `langchain_agent.py`

``Triager`` port on a LangChain agent.

**Create:** `LangChainTriager(agent: Runnable[Any, Any])`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `triage` | async method | `triage(ticket: Ticket) -> Triage` | Run the agent; any framework or provider error becomes ``TriageUnavailableError``. |

### `TriageState`

*data model* in `langgraph_workflow.py` · bases: `TypedDict`

Graph state. Plain JSON values only: checkpointers serialise it.

**Create:** `TriageState(subject: str, body: str, triage: dict[str, Any], review: str)`

### `LangGraphTriager`

*class* in `langgraph_workflow.py`

``Triager`` port on the triage graph; one checkpoint thread per ticket.

**Create:** `LangGraphTriager(graph: CompiledStateGraph[TriageState, None, TriageState, TriageState])`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `triage` | async method | `triage(ticket: Ticket) -> Triage` | Run to the end, or to the review pause (then ``review`` is ``NEEDS_REVIEW``). |
| `resume` | async method | `resume(ticket: Ticket, *, approved: bool) -> Triage` | Continue a paused ticket with the reviewer's answer. |

### `InMemoryOrderLookup`

*class* in `orders.py`

Order statuses from a dict: tests and local runs.

**Create:** `InMemoryOrderLookup(statuses: Mapping[str, str] | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `status` | method | `status(order_id: str) -> str \| None` | Return the status, or ``None`` for an unknown order. |

### `KeywordTriager`

*class* in `rules.py`

Triage by keyword match; first matching category wins, ``OTHER`` otherwise.

**Create:** `KeywordTriager()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `triage` | async method | `triage(ticket: Ticket) -> Triage` | Never raises: this is the last line of defence. |

### `TriageOutput`

*data model* in `schemas.py` · bases: `BaseModel`

Triage decision for one support ticket.

**Create:** `TriageOutput(category: Category = Field(description='Team that …, priority: Priority = Field(description='How fast t…, summary: Summary, order_id: str | None = Field(default=None, pattern=O…)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `normalise_order_id` | classmethod | `normalise_order_id(value: object) -> object` | Models write ``ab-1234`` or an empty string; accept both forms. |
| `to_domain` | method | `to_domain(ticket: Ticket, *, decided_by: str) -> Triage` | Map to the domain value (the only place that knows both shapes). |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `build_triage_agent` | `adk_agent.py` | `build_triage_agent(model: str \| BaseLlm, *, timeout_seconds: float, retry: RetryConfig = MODEL_RETRY) -> LlmAgent` | Build the agent once (in bootstrap). |
| `build_runner` | `adk_agent.py` | `build_runner(agent: LlmAgent, sessions: BaseSessionService) -> Runner` | The runner that drives ``agent``; sessions are created on first use. |
| `build_tools` | `langchain_agent.py` | `build_tools(orders: OrderLookup) -> list[BaseTool]` | Tools close over ports, so they are testable and swappable like any adapter. |
| `build_middleware` | `langchain_agent.py` | `build_middleware(fallback_model: BaseChatModel \| None, *, max_retries: int, retry_delay: float = 1.0) -> list[AgentMiddleware[Any, Any]]` | Order matters: redact first, then retry, then fall back, all under the limits. |
| `build_triage_agent` | `langchain_agent.py` | `build_triage_agent(model: BaseChatModel, *, tools: Sequence[BaseTool], fallback_model: BaseChatModel \| None = None, max_retries: int = 2, retry_delay: float = 1.0) -> Runnable[Any, Any]` | Build the compiled agent once (in bootstrap); it is safe to share between requests. |
| `build_triage_graph` | `langgraph_workflow.py` | `build_triage_graph(model: BaseChatModel, checkpointer: BaseCheckpointSaver[Any], *, retry: RetryPolicy = MODEL_RETRY) -> CompiledStateGraph[TriageState, None, TriageState, TriageState]` | Compile the graph once (in bootstrap): classify -> (urgent?) human_review -> end. |
| `route_after_classify` | `langgraph_workflow.py` | `route_after_classify(state: TriageState) -> str` | Urgent tickets wait for a person; the rest finish automatically. |
| `thread_config` | `langgraph_workflow.py` | `thread_config(ticket: Ticket) -> RunnableConfig` | Checkpoint thread and trace metadata for one ticket. |
| `parse_triage` | `schemas.py` | `parse_triage(raw: object, ticket: Ticket, *, decided_by: str) -> Triage` | Validate untrusted model output (dict, JSON text or model) into a ``Triage``. |
<!-- pycraft:end api -->

## How it works

**LangChain.** `build_triage_agent` compiles the agent once. Middleware runs
in list order around every model call: redact e-mails, count calls, retry
transient errors, then try the fallback model. The agent loops model, tools,
model until it answers with the `TriageOutput` tool (`ToolStrategy`).

```mermaid
flowchart TD
    input(["LangChainTriager.triage(ticket)"]) --> pii["PIIMiddleware: redact e-mail"]
    pii --> limit{"model calls below 6?"}
    limit -- no --> stop["ModelCallLimitMiddleware raises"]
    limit -- yes --> retry["ModelRetryMiddleware"]
    retry --> fb["ModelFallbackMiddleware: main model, then fallback model"]
    fb --> reply{"reply"}
    reply -- "lookup_order call" --> tool["lookup_order(order_id): OrderLookup port"]
    tool --> limit
    reply -- "TriageOutput call" --> parse["parse_triage: Pydantic validation"]
    parse --> triage(["Triage decided_by langchain"])
    stop --> unavailable(["TriageUnavailableError"])
```

**LangGraph.** The graph is `classify`, then `human_review` only for urgent
tickets. The checkpointer saves state after each step under the ticket's
thread id, so `resume` continues where `interrupt` paused.

```mermaid
flowchart LR
    start([START]) --> classify["classify: with_structured_output, RetryPolicy x3"]
    classify --> route{"priority urgent?"}
    route -- no --> finish([END])
    route -- yes --> review["human_review: interrupt"]
    review -- "Command resume True or False" --> finish
```

**ADK.** The runner drives the `LlmAgent`; ADK validates the reply against
`output_schema` and saves it in session state under `output_key`. The adapter
reads state after the run, because a retried attempt also emits an error
event that looks final.

```mermaid
flowchart TD
    run(["AdkTriager.triage(ticket)"]) --> runner["Runner.run_async: session ticket-ID"]
    runner --> agent["LlmAgent: retry_config, timeout"]
    agent --> state["session.state triage = validated output"]
    state --> parse["parse_triage"]
    parse --> triage(["Triage decided_by adk"])
    agent -- retries exhausted --> unavailable(["TriageUnavailableError"])
```

### Scenarios

**LangChain: tool call, then structured answer.**

```mermaid
sequenceDiagram
    participant Adapter as LangChainTriager
    participant Agent as create_agent graph
    participant Model
    participant Tool as lookup_order
    Adapter->>Agent: ainvoke messages, config with tags and metadata
    Agent->>Model: system prompt + ticket, e-mail redacted
    Model-->>Agent: call lookup_order AB-1234
    Agent->>Tool: lookup_order AB-1234
    Tool-->>Agent: refund pending
    Agent->>Model: tool result
    Model-->>Agent: call TriageOutput
    Agent-->>Adapter: structured_response
    Adapter-->>Adapter: parse_triage
```

**LangChain: main model down.** `ModelFallbackMiddleware` sends the same
request to the fallback model. If that fails too and retries run out,
`on_failure="error"` raises, the adapter raises `TriageUnavailableError`, and
the use case falls back to the rules.

```mermaid
sequenceDiagram
    participant Agent as create_agent graph
    participant Main as Main model
    participant Backup as Fallback model
    Agent->>Main: request
    Main-->>Agent: ConnectionError
    Agent->>Backup: same request
    Backup-->>Agent: TriageOutput call
```

**LangGraph: urgent ticket waits for a reviewer.**

```mermaid
sequenceDiagram
    participant Caller
    participant Adapter as LangGraphTriager
    participant Graph
    participant Saver as Checkpointer
    Caller->>Adapter: triage(ticket)
    Adapter->>Graph: ainvoke, thread ticket-T-1
    Graph->>Saver: save after classify
    Graph-->>Adapter: interrupt, question and triage
    Adapter-->>Caller: Triage review needs_review
    Caller->>Adapter: resume(ticket, approved=True)
    Adapter->>Graph: ainvoke Command resume True
    Graph->>Saver: load thread ticket-T-1
    Graph-->>Adapter: review approved
    Adapter-->>Caller: Triage review approved
```

**ADK: transient error retried.**

```mermaid
sequenceDiagram
    participant Adapter as AdkTriager
    participant Runner
    participant Model
    participant Sessions as Session service
    Adapter->>Runner: run_async new_message
    Runner->>Model: attempt 1
    Model-->>Runner: ConnectionError
    Runner->>Model: attempt 2 after backoff
    Model-->>Runner: JSON matching TriageOutput
    Runner->>Sessions: state triage = output
    Adapter->>Sessions: get_session
    Sessions-->>Adapter: state with triage
```

**Model returns output that breaks the schema** (any adapter): `parse_triage`
raises `TriageUnavailableError`, and the use case falls back.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `ticket_triage.application`, `ticket_triage.domain`

**Used by:** `ticket_triage`

**Third-party libraries:** `google`, `langchain`, `langchain_core`, `langgraph`, `pydantic`

```mermaid
flowchart LR
    ticket_triage_infrastructure["ticket_triage.infrastructure"]:::current
    ticket_triage_infrastructure --> ticket_triage_application["ticket_triage.application"]
    ticket_triage_infrastructure --> ticket_triage_domain["ticket_triage.domain"]
    ticket_triage["ticket_triage"] --> ticket_triage_infrastructure
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

The Pydantic contract at the boundary:

```python
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Ticket, TicketId
from ticket_triage.infrastructure.schemas import TriageOutput, parse_triage

ticket = Ticket(TicketId("T-1"), "c-1", "Refund", "order ab-1234")
raw = '{"category": "billing", "priority": "high", "summary": "Refund AB-1234", "order_id": "ab-1234"}'
print(parse_triage(raw, ticket, decided_by="demo").order_id)  # AB-1234
print(TriageOutput.model_json_schema()["additionalProperties"])  # False

try:
    parse_triage('{"category": "sales"}', ticket, decided_by="demo")
except TriageUnavailableError as exc:
    print(exc)  # demo returned invalid triage: 3 error(s)
```

The LangGraph workflow with a scripted model, paused for review and resumed:

```python
import asyncio
from typing import Any

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from ticket_triage.domain.models import Ticket, TicketId
from ticket_triage.infrastructure.langgraph_workflow import LangGraphTriager, build_triage_graph


class Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools: Any, **kwargs: Any) -> "Scripted":
        return self


answer = {"category": "account", "priority": "urgent", "summary": "Account taken over."}
model = Scripted(
    responses=[AIMessage("", tool_calls=[{"name": "TriageOutput", "args": answer, "id": "1"}])]
)
workflow = LangGraphTriager(build_triage_graph(model, InMemorySaver()))
ticket = Ticket(TicketId("T-9"), "c-1", "Hacked", "someone changed my password")


async def main() -> None:
    print((await workflow.triage(ticket)).review)  # needs_review
    print((await workflow.resume(ticket, approved=True)).review)  # approved


asyncio.run(main())
```
