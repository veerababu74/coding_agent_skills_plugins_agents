# Google ADK Recipes

Checked against google-adk 2.17. A working, tested adapter:
`examples/agent-frameworks/src/ticket_triage/infrastructure/adk_agent.py`.

## Adapter behind a port

```python
class AdkTriager:
    """``Triager`` port on an ADK runner; one session per ticket."""

    def __init__(self, runner: Runner, sessions: BaseSessionService) -> None:
        self._runner = runner
        self._sessions = sessions

    async def triage(self, ticket: Ticket) -> Triage:
        session_id = f"ticket-{ticket.id}"
        message = types.Content(role="user", parts=[types.Part(text=render_ticket(ticket))])
        try:
            async for _event in self._runner.run_async(
                user_id=ticket.customer_id,
                session_id=session_id,
                new_message=message,
                run_config=RunConfig(max_llm_calls=5),
            ):
                pass  # events feed tracing/plugins; the result is in session state
            session = await self._sessions.get_session(
                app_name=self._runner.app_name, user_id=ticket.customer_id, session_id=session_id
            )
        except Exception as exc:
            raise TriageUnavailableError(f"ADK agent failed: {type(exc).__name__}") from exc
        if session is None or OUTPUT_KEY not in session.state:
            raise TriageUnavailableError("ADK agent finished without a triage")
        return parse_triage(session.state[OUTPUT_KEY], ticket, decided_by="adk")
```

## Input guardrail: block before the model

Callbacks receive `google.adk.Context` (the older `CallbackContext` and
`ToolContext` names are aliases of it).

```python
def screen_input(callback_context: Context, llm_request: LlmRequest) -> LlmResponse | None:
    last = llm_request.contents[-1] if llm_request.contents else None
    text = "".join(part.text or "" for part in (last.parts or [])) if last else ""
    if looks_like_injection(text):
        logger.warning("blocked input", extra={"agent": callback_context.agent_name})
        return LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text="Request blocked.")])
        )
    return None  # continue to the model


agent = LlmAgent(..., before_model_callback=screen_input)
```

## Tool policy: authorise arguments

```python
def authorise_tool(
    tool: BaseTool, args: dict[str, Any], tool_context: Context
) -> dict[str, str] | None:
    tenant = tool_context.state.get("user:tenant")
    if tool.name == "get_order_status" and not order_belongs_to(args["order_id"], tenant):
        return {"error": "That order is not available."}  # skip the tool; the model sees this
    return None
```

## Model fallback answer

```python
def fallback_on_model_error(
    callback_context: Context, llm_request: LlmRequest, error: Exception
) -> LlmResponse | None:
    logger.error("model failed", extra={"error": type(error).__name__})
    return LlmResponse(
        content=types.Content(role="model", parts=[types.Part(text=SAFE_FALLBACK_JSON)])
    )


agent = LlmAgent(..., on_model_error_callback=fallback_on_model_error)
```

Prefer failing to the use case (which owns the fallback policy) unless a
canned answer is genuinely correct for every failure.

## Workflow: sequence with state hand-off

```python
writer = LlmAgent(name="writer", model=model, instruction=WRITE_PROMPT, output_key="draft")
reviewer = LlmAgent(
    name="reviewer", model=model, instruction="Review this draft:\n{draft}", output_key="review"
)

pipeline = Workflow(name="write_review", edges=[(START, writer, reviewer)])
runner = Runner(app_name="docs", node=pipeline, session_service=sessions, auto_create_session=True)
# session.state == {"draft": "...", "review": "..."}
```

## Workflow: route on a decision

```python
def classify(node_input: object) -> Event:
    return Event(
        route="urgent" if is_urgent(str(node_input)) else "normal", state={"checked": True}
    )


triage = Workflow(
    name="triage", edges=[(START, classify, {"urgent": escalate_agent, "normal": answer_agent})]
)
```

## Workflow: fan-out and join

```python
research = Workflow(
    name="research",
    edges=[(START, (search_web, search_docs), JoinNode(name="join"), summarise)],
    max_concurrency=4,
)
# the join emits {"search_web": ..., "search_docs": ...} to `summarise`
```

## Other model providers

```python
from google.adk.models.lite_llm import LiteLlm  # pip install "google-adk[extensions]"

agent = LlmAgent(name="triage", model=LiteLlm(model=settings.adk_model), ...)
```

Provider credentials come from the provider's own environment variables.

## Durable sessions

```python
def build_session_service(url: str | None) -> BaseSessionService:
    """Durable sessions when a database URL is set; in-memory for local runs."""
    if url:
        return DatabaseSessionService(db_url=url)  # e.g. postgresql+asyncpg://...
    return InMemorySessionService()
```

Needs `sqlalchemy[asyncio]` and the async driver (`asyncpg`, `aiosqlite`).
Delete old sessions on a schedule; keep PII out of state where possible.

## Offline test fake

```python
class FakeAdkModel(BaseLlm):
    """Fails ``failures`` times, then replies with ``replies`` in turn."""

    replies: Sequence[str] = (json.dumps(VALID_OUTPUT),)
    failures: int = 0
    calls: int = 0

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        del llm_request, stream
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionError("model unavailable")
        text = self.replies[min(self.calls - self.failures, len(self.replies)) - 1]
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))
```

Import `LlmRequest` and `LlmResponse` from `google.adk.models.llm_request` and
`google.adk.models.llm_response` (they are not re-exported for type checkers).
For a tool call, yield a part with `types.FunctionCall(name=..., args=...)`.
