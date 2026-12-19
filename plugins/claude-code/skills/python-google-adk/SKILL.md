---
name: python-google-adk
description: Build production Google ADK (Agent Development Kit) 2.x agents in Python - LlmAgent with output_schema and output_key, instructions with state templating, plain-function tools, callbacks as guardrails (before_model, before_tool, on_model_error), retry_config and timeout, RunConfig max_llm_calls limits, Workflow graphs (sequence, routes, fan-out and join) instead of the deprecated SequentialAgent/ParallelAgent/LoopAgent, multi-agent transfer and AgentTool, Runner and session services (in-memory for tests, database or Vertex AI in production), session state scopes, other models through LiteLlm, offline tests with a fake BaseLlm, and keeping ADK behind a port. Use when writing or reviewing google-adk code, or fixing PCF4xx findings.
---

# Google ADK, the production way

ADK is an adapter like any other framework: the use case depends on a port,
and one class implements it with an ADK agent and runner.

Reference: `examples/agent-frameworks/src/ticket_triage/infrastructure/adk_agent.py`
(tested offline in `tests/integration/test_adk_agent.py`). Workflow, callback
and session recipes: `references/adk-recipes.md`. Verified on google-adk 2.17.

## When ADK fits

- You run on Google's stack: Gemini models, Vertex AI Agent Engine, Google
  Cloud session and memory services.
- You want ADK's built-ins: the dev UI (`adk web`), evaluation (`adk eval`),
  OpenTelemetry traces, plugins.
- Other models work through `LiteLlm(model="anthropic/...")` (install
  `google-adk[extensions]`). If none of the above matters, LangChain/LangGraph or
  the provider SDK may be simpler (`python-langchain-langgraph`, `python-llm-apps`).

## Agent

```python
from google.adk.agents import LlmAgent
from google.adk.workflow import RetryConfig

MODEL_RETRY = RetryConfig(
    max_attempts=3, initial_delay=1.0, exceptions=[TimeoutError, ConnectionError]
)

agent = LlmAgent(
    name="ticket_triage",
    description="Decides category and priority for a support ticket.",  # used for routing
    model=settings.adk_model,  # from config; or LiteLlm(model=...)
    instruction=TRIAGE_INSTRUCTIONS,  # supports {state_key} templating
    output_schema=TriageOutput,  # Pydantic: ADK validates the reply
    output_key="triage",  # ...and stores it in session state
    include_contents="none",  # stateless task: no chat history
    retry_config=MODEL_RETRY,
    timeout=settings.timeout_seconds,
)
```

Rules:

1. **`output_schema` with `output_key`** (PCF401). Read the result from
   `session.state[output_key]` and validate it again at your boundary. Do not
   take the first `is_final_response()` event: with `retry_config`, each failed
   attempt also emits an error event that counts as final.
2. **Model ids from settings**, never literals spread through the code.
3. **Instructions from one prompts module**, versioned; `{key}` placeholders are
   filled from session state (`{tenant}`), so the template stays static.
4. **`include_contents="none"`** for single-shot tasks (classification,
   extraction): cheaper and no leakage between turns.
5. **Retries and timeouts on the agent**: `retry_config` for transient errors
   only, `timeout` for slow calls.
6. **Cap model calls per run**: `RunConfig(max_llm_calls=10)` passed to
   `run_async`; exceeding it raises `LlmCallsLimitExceededError`.

## Tools

Plain functions become tools: the docstring is the description, type hints
are the schema. Keep them small, typed, over ports (closures or
`functools.partial`), returning dicts or short strings.

```python
def build_order_tool(orders: OrderLookup) -> Callable[[str], dict[str, str]]:
    def get_order_status(order_id: str) -> dict[str, str]:
        """Return the status of an order, given its id like AB-1234."""
        status = orders.status(order_id)
        return {"order_id": order_id, "status": status or "unknown"}

    return get_order_status
```

Side-effect tools need an approval step (a `before_tool_callback` that checks a
policy, or a human confirmation flow) and an idempotency key.

## Callbacks are guardrails

| Callback | Use for | Short-circuit |
|---|---|---|
| `before_model_callback` | input guardrails, PII redaction, prompt-injection screening | return an `LlmResponse` to skip the model |
| `after_model_callback` | output checks, redaction, metrics | return a replacement `LlmResponse` |
| `before_tool_callback` | authorisation, argument policy, approval | return a `dict` to skip the tool |
| `on_model_error_callback` | fallback answer when the model fails | return an `LlmResponse` |
| `on_tool_error_callback` | tool failure as data for the model | return a `dict` |

Callbacks must be fast and side-effect free (except logging and metrics).

## Orchestration: `Workflow`

`SequentialAgent`, `ParallelAgent` and `LoopAgent` are deprecated in ADK 2.x
(PCF403). Use `Workflow` with edges:

```python
from google.adk import Event, Workflow
from google.adk.workflow import START, JoinNode

pipeline = Workflow(name="write_review", edges=[(START, writer, reviewer)])  # sequence


def classify(node_input: object) -> Event:
    return Event(route="urgent" if is_urgent(node_input) else "normal")


routed = Workflow(name="triage", edges=[(START, classify, {"urgent": escalate, "normal": answer})])
fan_out = Workflow(
    name="research", edges=[(START, (search_web, search_docs), JoinNode(name="join"), summarise)]
)
```

- Agents pass data through session state: one agent's `output_key` is the next
  one's `{placeholder}`.
- Nodes may be agents, tools or plain functions; functions return an `Event`
  with `route=` and/or `state=`.
- `Workflow` takes `retry_config`, `timeout` and `max_concurrency` too.
- A `Workflow` cannot yet be an `LlmAgent` sub-agent; until it can, the old
  workflow agents are acceptable only in that position.

## Multi-agent

- `sub_agents=[...]` lets a coordinator transfer control; each sub-agent needs a
  precise `description`. Restrict with `disallow_transfer_to_parent` /
  `disallow_transfer_to_peers` when the flow must not bounce.
- `AgentTool(agent)` when the coordinator should call a specialist and keep
  control (the result comes back like a tool result).
- Give specialists smaller limits and cheaper models where evals allow.

## Runner and sessions

```python
sessions = DatabaseSessionService(db_url=settings.session_db_url)  # production
runner = Runner(app_name=APP_NAME, agent=agent, session_service=sessions, auto_create_session=True)

async for event in runner.run_async(
    user_id=user_id,
    session_id=session_id,
    new_message=message,
    run_config=RunConfig(max_llm_calls=10),
):
    publish_progress(event)  # optional: streaming, tracing
session = await sessions.get_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
```

- Build the agent, runner and session service **once** (composition root).
- `InMemoryRunner` is for tests and notebooks; `InMemorySessionService` only
  as the composition root's local default (PCF402). Production:
  `DatabaseSessionService` (async SQLAlchemy URL; install `sqlalchemy[asyncio]`
  and the driver) or `VertexAiSessionService`, chosen from settings.
- One session per conversation or job; state keys prefixed `user:` (per user,
  across sessions), `app:` (global) or `temp:` (this invocation only).
- Wrap every ADK exception at the adapter edge into your domain error.

## Testing offline

Subclass `BaseLlm` and yield scripted `LlmResponse`s; the real agent, runner,
callbacks and session service run:

```python
class FakeAdkModel(BaseLlm):
    replies: Sequence[str] = ('{"category": "billing", ...}',)
    failures: int = 0
    calls: int = 0

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionError("model unavailable")
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=self.replies[0])])
        )
```

Test: output lands in state, retry recovers a transient error, persistent
failure maps to the domain error, schema-breaking output is rejected,
callbacks block what they should, `max_llm_calls` stops a looping agent. Pass a
zero-delay `RetryConfig` in tests. Use `adk eval` datasets for quality.

## Checklist

- [ ] ADK behind a port; framework errors wrapped at the adapter.
- [ ] `output_schema` + `output_key`; result read from session state and validated.
- [ ] Model id from settings; `retry_config`, `timeout`, `RunConfig(max_llm_calls=...)`.
- [ ] Guardrail callbacks for input, tools and model errors.
- [ ] `Workflow` for orchestration; no deprecated workflow agents.
- [ ] Durable session service in production; one session per conversation.
- [ ] Offline tests with a fake `BaseLlm`.

## Finding codes (framework_check)

| Code | Problem | Fix |
|---|---|---|
| PCF401 | `LlmAgent(output_schema=...)` without `output_key` | add `output_key=` and read session state |
| PCF402 | `InMemoryRunner`, or `InMemorySessionService` outside the composition root | session service chosen in bootstrap from settings (durable in production) |
| PCF403 | `SequentialAgent` / `ParallelAgent` / `LoopAgent` | `Workflow(edges=[...])` |
