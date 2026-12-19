---
name: python-langchain-langgraph
description: Build production LangChain 1.x agents and LangGraph 1.x workflows in Python - choosing raw SDK vs LangChain vs LangGraph, init_chat_model with config-driven model ids, create_agent with tools over ports, ToolStrategy structured output, middleware (PII redaction, retry with on_failure="error", model fallback, model and tool call limits, human-in-the-loop, summarization), StateGraph with JSON-safe state, RetryPolicy and TimeoutPolicy, checkpointers (InMemorySaver in tests, Postgres in production), interrupt and Command(resume), Send fan-out, Runtime context, tracing metadata, offline tests with fake chat models, and removed 0.x APIs. Use when writing or reviewing LangChain or LangGraph code, migrating from LLMChain/AgentExecutor/create_react_agent, or fixing PCF3xx findings.
---

# LangChain and LangGraph, the production way

Frameworks are **adapters**. The use case depends on a port (`Triager`,
`Answerer`); one class implements it with LangChain or LangGraph. Swapping or
upgrading the framework then touches one module, and the tests prove it.

Reference: `examples/agent-frameworks` (one use case on LangChain, LangGraph
and ADK, all tested offline). Patterns and test fakes:
`references/langchain-langgraph-recipes.md`. Verified on langchain 1.7,
langchain-core 1.9, langgraph 1.3.

## Pick the tool

| You need | Use |
|---|---|
| One model call, structured output, your own small loop | The provider SDK (`python-llm-apps`) |
| A model that decides which tools to call, with standard guardrails | LangChain `create_agent` + middleware |
| Steps *you* decide, branching, durable state, pause for a human, fan-out | LangGraph `StateGraph` |
| Many providers behind one interface | `init_chat_model("provider:model")` |

## Models

```python
from langchain.chat_models import init_chat_model

model = init_chat_model(settings.model, timeout=settings.timeout_seconds, max_retries=0)
```

- Model ids come from settings (`"anthropic:claude-opus-5-5"`), never from code
  scattered across modules. Install the provider package (`langchain-anthropic`).
- Set a **timeout** on every model. Put retries in one place: either the SDK
  (`max_retries`) or `ModelRetryMiddleware` / `RetryPolicy`, not both (retries
  multiply).
- Build models and agents **once** in the composition root; they are reusable
  across requests.

## Agents: `create_agent`

```python
agent = create_agent(
    model,
    tools=build_tools(orders),  # @tool functions closing over ports
    system_prompt=TRIAGE_INSTRUCTIONS,  # versioned, from application/prompts.py
    response_format=ToolStrategy(TriageOutput),  # one Pydantic schema
    middleware=[
        PIIMiddleware("email", strategy="redact", apply_to_input=True),
        ModelCallLimitMiddleware(run_limit=6, exit_behavior="error"),
        ToolCallLimitMiddleware(run_limit=3, exit_behavior="continue"),
        ModelRetryMiddleware(max_retries=2, on_failure="error"),
        ModelFallbackMiddleware(fallback_model),
    ],
    name="ticket_triage",
)
state = await agent.ainvoke({"messages": [message]}, config=config)
result = state["structured_response"]
```

Rules:

1. **Tools are small, typed, documented functions over ports.** The docstring is
   the description the model reads; parameters are typed; the tool returns a
   short string or JSON, and reports "not found" as data, not an exception.
   Side-effect tools need approval (`HumanInTheLoopMiddleware`) and idempotency.
2. **Structured output with one Pydantic model** (`ToolStrategy(Schema)`, or
   `ProviderStrategy` where the provider supports native schemas). Validate again
   at the adapter boundary and treat invalid output as a failure.
3. **Limits are mandatory**: `ModelCallLimitMiddleware` on every agent (PCF304),
   `ToolCallLimitMiddleware` for expensive tools. `recursion_limit` is only a
   backstop: every middleware hook is a graph step, so it counts far more than
   model calls.
4. **`ModelRetryMiddleware(on_failure="error")`** (PCF303). The default
   `"continue"` hides the final error in the chat as an AI message; the agent
   carries on and the failure surfaces later as "invalid output".
5. **Middleware order is the wrapping order**: the first entry is outermost.
   Redact before anything sees the text; put limits outside retries; put the
   fallback inside the retry so each attempt tries main then fallback.
6. **Human approval**: `HumanInTheLoopMiddleware(interrupt_on={"refund": True})`
   plus a checkpointer; resume with
   `Command(resume={"decisions": [{"type": "approve"}]})`.
7. **Long conversations**: `SummarizationMiddleware` instead of unbounded history.
8. **Custom behaviour** through middleware (`@before_model`, `@wrap_model_call`,
   `@wrap_tool_call`, `@dynamic_prompt`), not by forking the agent loop.
9. **Wrap framework errors once**, at the adapter edge, chained:
   `raise TriageUnavailableError(...) from exc`; the use case decides the
   fallback.

## Workflows: LangGraph `StateGraph`

```python
class TriageState(TypedDict, total=False):
    subject: str
    body: str
    triage: dict[str, Any]  # JSON-safe: model_dump(mode="json")
    review: str


graph = StateGraph(TriageState)
graph.add_node(
    "classify",
    classify,
    retry_policy=RetryPolicy(max_attempts=3, retry_on=(TimeoutError, ConnectionError)),
)
graph.add_node("human_review", human_review)
graph.add_edge(START, "classify")
graph.add_conditional_edges("classify", route_after_classify, ["human_review", END])
graph.add_edge("human_review", END)
app = graph.compile(checkpointer=checkpointer, name="ticket_triage")
```

Rules:

1. **State is a `TypedDict` of JSON-safe values.** Pydantic objects or custom
   classes in state trigger checkpoint deserialisation warnings (and will be
   blocked): store `model_dump(mode="json")`. Use reducers for lists that nodes
   append to (`Annotated[list[str], operator.add]`, `add_messages`).
2. **Nodes are small async functions** that return only the keys they change.
   Routing functions are pure and tested on their own.
3. **`RetryPolicy` per node, transient errors only** (`retry_on=`), and a
   `TimeoutPolicy(run_timeout=...)` on nodes that call slow services.
4. **Checkpointer whenever state must survive** a step: `InMemorySaver` in tests,
   `AsyncPostgresSaver` (`langgraph-checkpoint-postgres`, call `setup()` once at
   deploy) or SQLite in production. One `thread_id` per conversation or job.
5. **Human-in-the-loop with `interrupt(payload)`** inside a node and
   `Command(resume=value)` to continue; `compile()` needs a checkpointer
   (PCF305). Code before `interrupt()` in the same node runs again on resume:
   keep it idempotent or split the node.
6. **Fan-out with `Send`** for map-reduce (one branch per document), with a
   reducer to collect results.
7. **Runtime dependencies through `context_schema`** (a dataclass passed as
   `context=` and read via `runtime: Runtime[Ctx]`), not globals.
8. **Draw the graph for the docs**: `app.get_graph().draw_mermaid()`.

## Tracing and metadata

Pass a config on every call:

```python
config = {
    "configurable": {"thread_id": f"ticket-{ticket.id}"},
    "run_name": "triage_ticket",
    "tags": ["ticket-triage", "langgraph"],
    "metadata": {"ticket_id": ticket.id, "prompt_version": PROMPT_VERSION},
}
```

LangSmith (`LANGSMITH_TRACING=true`) or OpenTelemetry picks these up. Keep
customer content out of metadata; redact PII before it reaches the model and
the trace (`python-ai-observability`).

## Testing offline

- Subclass `FakeMessagesListChatModel` (add `bind_tools` returning `self`) and
  script `AIMessage`s: tool calls, then the `TriageOutput` tool call. The real
  agent, middleware and graph run; only the model is fake.
- Assert behaviour: tool results reached the model, PII was redacted, retry
  and fallback happened, limits stopped a looping model, invalid output becomes
  the domain error, interrupt pauses and resume continues.
- Inject retry policies with zero delay in tests; production keeps backoff.
- Turn LangGraph deprecation warnings into errors in pytest
  (`filterwarnings = ["error::langgraph.warnings.LangGraphDeprecationWarning"]`)
  so upgrades surface removed APIs early.

## Removed or deprecated (0.x) APIs

| Old | Now |
|---|---|
| `LLMChain`, `ConversationChain`, `RetrievalQA` | `prompt \| model \| parser` (LCEL) or `create_agent` |
| `initialize_agent`, `AgentExecutor` | `langchain.agents.create_agent` |
| `langgraph.prebuilt.create_react_agent` | `langchain.agents.create_agent` |
| `ConversationBufferMemory` and other `langchain.memory` | checkpointer + `thread_id`; `SummarizationMiddleware` |
| `langchain.llms`, `langchain.chat_models.ChatX`, `langchain.vectorstores`, `langchain.document_loaders` | provider packages (`langchain-anthropic`...), `langchain_core`, integration packages |

`langchain-classic` keeps the old APIs for migration only; new code does not
import it (PCF301).

## Checklist

- [ ] Framework behind a port; adapter wraps framework errors.
- [ ] Model ids from settings; timeouts set; one retry layer.
- [ ] Tools typed, documented, over ports; side effects approved.
- [ ] One Pydantic schema for structured output; validated at the boundary.
- [ ] `ModelCallLimitMiddleware`; `ModelRetryMiddleware(on_failure="error")`; fallback model.
- [ ] Graph state JSON-safe; `RetryPolicy` on transient errors; checkpointer for interrupts.
- [ ] Trace config with run name, tags, metadata (prompt version).
- [ ] Offline tests with fake models through the real framework code.

## Finding codes (framework_check)

| Code | Problem | Fix |
|---|---|---|
| PCF301 | Removed LangChain 0.x API (`LLMChain`, `initialize_agent`, `langchain.memory`...) | `create_agent`, LCEL, checkpointers, provider packages |
| PCF302 | `langgraph.prebuilt.create_react_agent` | `langchain.agents.create_agent` |
| PCF303 | `ModelRetryMiddleware` without `on_failure` | `on_failure="error"` |
| PCF304 | `create_agent` without `ModelCallLimitMiddleware` | add `ModelCallLimitMiddleware(run_limit=..., exit_behavior="error")` |
| PCF305 | `interrupt()` used but `compile()` has no checkpointer | `compile(checkpointer=...)` |
