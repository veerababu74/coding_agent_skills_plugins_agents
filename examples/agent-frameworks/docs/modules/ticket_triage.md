# `ticket_triage`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The top-level package holds the composition root and the settings. Everything
else (CLI, tests) gets a ready `TriageTicket` use case from
`bootstrap.build_use_case`, so choosing a framework is configuration, not code.

* `config.py`: `Settings`, a pydantic-settings model read from `TRIAGE_*`
  environment variables. It is validated once at startup (ranges, the ADK
  backend needs a model) and frozen afterwards.
* `bootstrap.py`: the only module that imports every framework. It builds the
  configured adapter (rules, LangChain, LangGraph or ADK) and wraps it in the
  use case with the rules triager as fallback. Model construction is injected
  (`chat_model=`, `adk_model=`), which is how the tests run every backend
  offline with fake models.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Ticket triage: one use case, three agent frameworks (LangChain, LangGraph, Google ADK). |
| `bootstrap.py` | Composition root: the only module that picks concrete classes and frameworks. |
| `config.py` | Settings from ``TRIAGE_*`` environment variables (pydantic-settings). |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class Backend {
        <<enumeration>>
        +RULES
        +LANGCHAIN
        +LANGGRAPH
        +ADK
    }
    class Settings {
        +backend: Backend
        +model: str
        +fallback_model: str
        +adk_model: str
        +adk_sessions_url: str
        +timeout_seconds: float
        +max_retries: int
        +backend_has_a_model() Self
    }
    Settings --> Backend : backend
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `Backend`

*enum* in `config.py` · bases: `StrEnum`

Which triager answers first.

**Values:** `RULES`, `LANGCHAIN`, `LANGGRAPH`, `ADK`

### `Settings`

*data model* in `config.py` · bases: `BaseSettings`

Application settings; immutable after startup.

**Create:** `Settings(backend: Backend = Backend.RULES, model: str = Field(default='anthropic:clau…, fallback_model: str | None = Field(default='anthropic:clau…, adk_model: str | None = Field(default=None, descripti…, adk_sessions_url: str | None = Field(default=None, descripti…, timeout_seconds: float = Field(default=60.0, gt=0, le=…, max_retries: int = Field(default=2, ge=0, le=5))`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `backend_has_a_model` | method | `backend_has_a_model() -> Self` | The ADK backend has no sensible default model: require one. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `default_chat_model` | `bootstrap.py` | `default_chat_model(name: str, *, timeout_seconds: float) -> BaseChatModel` | A chat model from a ``provider:model`` id; retries belong to the agent, not the SDK. |
| `build_triager` | `bootstrap.py` | `build_triager(settings: Settings, *, chat_model: ChatModelFactory \| None = None, adk_model: str \| BaseLlm \| None = None, orders: OrderLookup \| None = None) -> Triager` | The primary triager for ``settings.backend``; tests pass fake models. |
| `build_session_service` | `bootstrap.py` | `build_session_service(url: str \| None) -> BaseSessionService` | Durable ADK sessions when a database URL is set; in-memory for local runs. |
| `build_use_case` | `bootstrap.py` | `build_use_case(settings: Settings, primary: Triager \| None = None) -> TriageTicket` | The use case with the configured primary triager and the rules fallback. |
<!-- pycraft:end api -->

## How it works

`build_use_case` asks `build_triager` for the primary triager, then adds the
`KeywordTriager` fallback and the timeout from the settings.
For the ADK backend, `build_session_service` picks the session store:
`DatabaseSessionService` when `TRIAGE_ADK_SESSIONS_URL` is set (for example
`sqlite+aiosqlite:///sessions.db` or a `postgresql+asyncpg://` URL), so
conversations survive restarts, and `InMemorySessionService` otherwise.

```mermaid
flowchart TD
    env(["TRIAGE_* environment variables"]) --> settings["Settings(): validated, frozen"]
    settings --> backend{"settings.backend"}
    backend -- rules --> rules["KeywordTriager"]
    backend -- langchain --> lc["init_chat_model + build_triage_agent: LangChainTriager"]
    backend -- langgraph --> lg["init_chat_model + build_triage_graph + InMemorySaver: LangGraphTriager"]
    backend -- adk --> sessions{"settings.adk_sessions_url"}
    sessions -- set --> db["DatabaseSessionService: sessions survive restarts"]
    sessions -- unset --> mem["InMemorySessionService: local runs"]
    db --> adk["LlmAgent + Runner: AdkTriager"]
    mem --> adk
    rules --> use_case
    lc --> use_case
    lg --> use_case
    adk --> use_case["TriageTicket(primary, KeywordTriager fallback, timeout)"]
```

### Scenarios

**Startup with a bad setting.** `Settings()` raises `ValidationError` before
any ticket is read; the CLI prints it and exits with code 2.

```mermaid
sequenceDiagram
    participant CLI
    participant Settings
    CLI->>Settings: Settings()
    Settings-->>CLI: ValidationError: TRIAGE_ADK_MODEL is required
    CLI-->>CLI: write to stderr, exit 2
```

**Tests swap the model.** `build_triager(settings, chat_model=lambda name: fake)`
builds the real agent around a fake model: same middleware, same graph, no
network.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `ticket_triage.application`, `ticket_triage.domain`, `ticket_triage.infrastructure`

**Used by:** `ticket_triage.interfaces`

**Third-party libraries:** `google`, `langchain`, `langchain_core`, `langgraph`, `pydantic`, `pydantic_settings`

```mermaid
flowchart LR
    ticket_triage["ticket_triage"]:::current
    ticket_triage --> ticket_triage_application["ticket_triage.application"]
    ticket_triage --> ticket_triage_domain["ticket_triage.domain"]
    ticket_triage --> ticket_triage_infrastructure["ticket_triage.infrastructure"]
    ticket_triage_interfaces["ticket_triage.interfaces"] --> ticket_triage
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

Build the use case from explicit settings and triage a ticket offline:

```python
import asyncio

from ticket_triage.bootstrap import build_use_case
from ticket_triage.config import Backend, Settings
from ticket_triage.domain.models import Ticket, TicketId

settings = Settings(_env_file=None, backend=Backend.RULES)
triage = asyncio.run(
    build_use_case(settings)(Ticket(TicketId("T-1"), "c-1", "Parcel late", "tracking is stuck"))
)
print(triage.category, triage.priority)  # shipping normal
```

A setting out of range stops startup:

```python
from pydantic import ValidationError

from ticket_triage.config import Settings

try:
    Settings(_env_file=None, timeout_seconds=0)
except ValidationError as exc:
    print(exc.errors()[0]["loc"])  # ('timeout_seconds',)
```
