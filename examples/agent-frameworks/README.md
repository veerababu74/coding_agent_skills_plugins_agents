# Ticket triage: LangChain, LangGraph and Google ADK, the production way

One use case (decide category and priority of a support ticket) implemented
on three agent frameworks behind one port. Pick the framework with a setting;
the domain and the use case never import any of them.

```bash
make install && make check          # offline: every adapter is tested with fake models
uv run ticket-triage --subject "Charged twice" --body "Order AB-1234 was charged twice"
TRIAGE_BACKEND=langchain uv run ticket-triage --subject "..." --body "..."   # needs Claude credentials
```

| Backend (`TRIAGE_BACKEND`) | Adapter | Shows |
|---|---|---|
| `rules` (default) | `infrastructure/rules.py` | Deterministic fallback; runs with no API key |
| `langchain` | `infrastructure/langchain_agent.py` | `create_agent`, tools over ports, `ToolStrategy` structured output, middleware: PII redaction, retry (`on_failure="error"`), model fallback, call limits |
| `langgraph` | `infrastructure/langgraph_workflow.py` | `StateGraph` with JSON-safe state, `RetryPolicy`, checkpointer per ticket thread, `interrupt` + `Command(resume=...)` for human review |
| `adk` | `infrastructure/adk_agent.py` | `LlmAgent` with `output_schema` + `output_key`, `retry_config`, `timeout`, `Runner` + session service |

## Production rules shown here

- **Frameworks are adapters** (`pyproject.toml` import contracts): use cases import
  no framework, and the three adapters are independent of each other.
- **One Pydantic v2 contract** (`infrastructure/schemas.py`): `extra="forbid"`,
  field descriptions written for the model, validation at the boundary.
- **Failure is planned**: deadline in the use case, retries on transient errors,
  fallback model, then the rules triager. Bad model output is a fallback, not a crash.
- **Limits**: model-call and tool-call caps stop runaway agents.
- **Settings** with pydantic-settings (`config.py`): validated and frozen at startup.
- **Prompts** in one place (`application/prompts.py`), versioned in trace metadata.

## Lessons learned while building it (verified against the installed versions)

- `ModelRetryMiddleware` defaults to `on_failure="continue"`: after the last retry
  it hides the error in the chat and the agent carries on. Set `"error"`.
- In LangChain agents every middleware hook is a graph step, so `recursion_limit`
  counts far more than model calls. Cap with `ModelCallLimitMiddleware`; keep the
  recursion limit as a generous backstop.
- LangGraph checkpoints warn (and will refuse) to deserialise arbitrary classes:
  keep graph state JSON-safe (`model_dump(mode="json")`).
- ADK emits an error event that looks final for each retried attempt: read the
  result from session state (`output_key`), not from the first final event.

## Documentation

`docs/architecture.md` and one page per package in `docs/modules/`, with Mermaid
flow and sequence diagrams for every scenario. `make docs` checks them.
