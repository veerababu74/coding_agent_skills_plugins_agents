# LangChain and LangGraph Recipes

Checked against langchain 1.7, langchain-core 1.9, langgraph 1.3 and
langgraph-checkpoint-postgres 3.3. Working versions of the agent and graph:
`examples/agent-frameworks/src/ticket_triage/infrastructure/`.

## Tools over ports

```python
def build_tools(orders: OrderLookup) -> list[BaseTool]:
    """Tools close over ports: testable with fakes, swappable like any adapter."""

    @tool
    def lookup_order(order_id: str) -> str:
        """Return the status of an order, given its id like AB-1234."""
        status = orders.status(order_id)
        return status if status is not None else f"No order {order_id} found."

    return [lookup_order]
```

Docstring = what the model reads. Return short text or JSON; cap long output.

## Tool errors as data, not crashes

```python
@wrap_tool_call
async def tool_errors_as_data(
    request: ToolCallRequest, handler: Callable[..., Awaitable[ToolMessage]]
) -> ToolMessage:
    try:
        return await handler(request)
    except Exception as exc:
        logger.exception("tool failed", extra={"tool": request.tool_call["name"]})
        return ToolMessage(
            content=f"Tool failed: {type(exc).__name__}. Try another approach or answer without it.",
            tool_call_id=request.tool_call["id"],
            status="error",
        )
```

The model sees an error result and can recover; the traceback goes to logs,
not to the model.

## Custom model middleware: timing and dynamic prompts

```python
@wrap_model_call
async def timed(
    request: ModelRequest, handler: Callable[..., Awaitable[ModelResponse]]
) -> ModelResponse:
    started = time.perf_counter()
    try:
        return await handler(request)
    finally:
        MODEL_LATENCY.record(time.perf_counter() - started)


@dynamic_prompt
def tenant_prompt(request: ModelRequest) -> str:
    return render_system_prompt(tenant=request.runtime.context.tenant)
```

## Human approval for side-effect tools

```python
agent = create_agent(
    model,
    tools=[refund_order, lookup_order],
    middleware=[HumanInTheLoopMiddleware(interrupt_on={"refund_order": True}), ...],
    checkpointer=checkpointer,  # required: the run pauses and resumes
)

config = {"configurable": {"thread_id": f"ticket-{ticket_id}"}}
state = await agent.ainvoke({"messages": [message]}, config)
if "__interrupt__" in state:
    request = state["__interrupt__"][0].value  # action_requests, review_configs
    ...  # store it, notify a reviewer

# later, when the reviewer decides
await agent.ainvoke(Command(resume={"decisions": [{"type": "approve"}]}), config)
# other decisions: {"type": "reject", "message": "..."}, {"type": "edit", ...}
```

## Simple pipelines: LCEL, no agent

```python
summarise = (
    ChatPromptTemplate.from_messages([("system", SUMMARY_PROMPT), ("human", "{text}")])
    | model.with_retry(stop_after_attempt=3)
    | StrOutputParser()
)
summary = await summarise.ainvoke({"text": document})
```

Use `with_fallbacks([cheaper_model])` on a runnable for a model fallback
without an agent.

## Postgres checkpointer in production

```python
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with AsyncPostgresSaver.from_conn_string(settings.checkpoint_url) as saver:
        app.state.triager = LangGraphTriager(build_triage_graph(model, saver))
        yield
```

Run `await saver.setup()` once per database (a deploy step or migration job),
not on every start. Checkpoints grow: delete old threads on a schedule.

## Fan-out with `Send` and a reducer

```python
class State(TypedDict, total=False):
    documents: list[str]
    summaries: Annotated[list[str], operator.add]  # reducer: branches append


def fan_out(state: State) -> list[Send]:
    return [Send("summarise", {"documents": [doc]}) for doc in state["documents"]]


graph.add_conditional_edges(START, fan_out, ["summarise"])
```

Bound the fan-out (chunk big inputs) so one request cannot start thousands
of model calls.

## Runtime context instead of globals

```python
@dataclass(frozen=True)
class Context:
    tenant: str


async def summarise(state: State, runtime: Runtime[Context]) -> State:
    return {"summaries": [await summarise_for(runtime.context.tenant, state["documents"][0])]}


graph = StateGraph(State, context_schema=Context)
await app.ainvoke(inputs, context=Context(tenant="acme"))
```

## Node timeouts

```python
graph.add_node(
    "fetch", fetch, timeout=TimeoutPolicy(run_timeout=10), retry_policy=RetryPolicy(max_attempts=3)
)
```

A slow node raises `NodeTimeoutError`; map it to your domain error at the adapter.

## Streaming to a UI

```python
async for token, metadata in agent.astream({"messages": [message]}, config, stream_mode="messages"):
    if metadata.get("langgraph_node") == "model":
        await websocket.send_text(str(token.content))
```

`stream_mode="updates"` streams one dict per finished node (progress bars,
audit logs).

## Test fakes

```python
class FakeChatModel(FakeMessagesListChatModel):
    """Replays scripted messages; accepts tools; records what it was sent."""

    seen: list[list[BaseMessage]] = []  # noqa: RUF012

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        return self

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def structured(**args: Any) -> AIMessage:
    """The model 'calls' the output schema tool (ToolStrategy)."""
    return AIMessage(content="", tool_calls=[{"name": "TriageOutput", "args": args, "id": "out"}])
```

A failing variant raises for the first N calls to test retries and fallbacks.
Pass zero-delay retry settings in tests.
