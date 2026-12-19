# `support_assistant`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Top-level modules of the support assistant: configuration, the
composition root and logging setup.

`bootstrap.py` is the **composition root**. It is the only module that
imports the Anthropic SDK client constructor, picks concrete adapters and
stacks the resilience decorators around each Claude model:

`FallbackChatModel` > `CircuitBreakerChatModel` > `InstrumentedChatModel` >
`AnthropicChatModel` (the SDK retries transient errors inside).

The provider is a **Strategy registry** (`PROVIDERS`): `anthropic` builds
the Claude chain, `offline` builds a deterministic extractive model that
needs no key, which is what tests, CI and `make eval` use. A new provider is
one factory function plus one registry line. `config.py` reads every
setting from `APP_*` environment variables into a frozen `Settings`, with
model ids and prices kept there (and only there).

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Support assistant: RAG answers and a bounded tool-using agent on Claude. |
| `bootstrap.py` | Composition root: the one place that picks concrete adapters and wires them. |
| `config.py` | Typed settings loaded once from ``APP_*`` environment variables. |
| `logging_config.py` | Production logging setup: structured JSON or readable console output. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class Container {
        <<dataclass>>
        +settings: Settings
        +model: ChatModel
        +retriever: Retriever
        +answer_question: AnswerQuestion
        +ingest: IngestDocuments
        +tickets: InMemoryTicketDesk
        +agent(approver) SupportAgent
    }
    class Environment {
        <<enumeration>>
        +DEVELOPMENT
        +TEST
        +PRODUCTION
    }
    class Settings {
        <<dataclass>>
        +environment: Environment
        +log_level: str
        +log_json: bool
        +service_name: str
        +llm_provider: str
        +llm_models: tuple
        +llm_timeout_seconds: float
        +llm_max_retries: int
        +llm_effort: str
        +server_fallbacks: bool
        +breaker_failures: int
        +breaker_reset_seconds: float
        +telemetry: str
        +trace_content: str
        +docs_dir: Path
        +prices: Mapping
        +from_env() Self
    }
    class ContextFilter {
        +filter(record) bool
    }
    class RedactingFilter {
        +filter(record) bool
    }
    class JsonFormatter {
        +format(record) str
    }
    class ConsoleFormatter {
        +format(record) str
    }
    Container --> AnswerQuestion : answer_question
    Container --> ChatModel : model
    Container --> InMemoryTicketDesk : tickets
    Container --> IngestDocuments : ingest
    Container --> Retriever : retriever
    Container --> Settings : settings
    Settings --> Environment : environment
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `Container`

*dataclass* in `bootstrap.py`

Wired application objects handed to the interfaces layer.

**Create:** `Container(settings: Settings, model: ChatModel, retriever: Retriever, answer_question: AnswerQuestion, ingest: IngestDocuments, tickets: InMemoryTicketDesk)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `agent` | method | `agent(approver: Approver \| None = None) -> SupportAgent` | A new agent per conversation; tools share the container's stores. |

### `Environment`

*enum* in `config.py` · bases: `StrEnum`

Deployment environments.

**Values:** `DEVELOPMENT`, `TEST`, `PRODUCTION`

### `Settings`

*dataclass* in `config.py`

Immutable configuration.

**Create:** `Settings(environment: Environment = Environment.DEVELOPMENT, log_level: str = 'INFO', log_json: bool = False, service_name: str = 'support-assistant', llm_provider: str = 'offline', llm_models: tuple[str, ...] = DEFAULT_MODELS, llm_timeout_seconds: float = 60.0, llm_max_retries: int = 2, llm_effort: str | None = None, server_fallbacks: bool = True, breaker_failures: int = 3, breaker_reset_seconds: float = 30.0, telemetry: str = 'none', trace_content: str = 'metadata_only', docs_dir: Path = DEFAULT_DOCS, prices: Mapping[str, tuple[float, float]] = field(default_factory=lambda:…)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `from_env` | classmethod | `from_env() -> Self` | Build settings from ``APP_*`` environment variables. |

### `ContextFilter`

*class* in `logging_config.py` · bases: `Filter`

Copies static fields (e.g. service name) and ``log_context`` fields onto records.

**Create:** `ContextFilter(static_fields: Mapping[str, Any] | None = None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `filter` | method | `filter(record: logging.LogRecord) -> bool` | Enrich the record; never drops it. |

### `RedactingFilter`

*class* in `logging_config.py` · bases: `Filter`

Masks sensitive extra fields and secret-looking substrings in messages.

**Create:** `RedactingFilter()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `filter` | method | `filter(record: logging.LogRecord) -> bool` | Redact in place; never drops the record. |

### `JsonFormatter`

*class* in `logging_config.py` · bases: `Formatter`

Renders each record as a single-line JSON object.

**Create:** `JsonFormatter()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `format` | method | `format(record: logging.LogRecord) -> str` | Serialise the record, its extra fields and any exception. |

### `ConsoleFormatter`

*class* in `logging_config.py` · bases: `Formatter`

Human-friendly format for local development: ``... message key=value``.

**Create:** `ConsoleFormatter()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `format` | method | `format(record: logging.LogRecord) -> str` | Append extra fields as ``key=value`` pairs. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `configure_observability` | `bootstrap.py` | `configure_observability(settings: Settings) -> Telemetry \| None` | Logging and telemetry, once per process, before the first LLM call. |
| `build_client` | `bootstrap.py` | `build_client(settings: Settings) -> anthropic.Anthropic` | One SDK client per process: explicit timeout and retries, native OTel spans. |
| `sdk_tracing` | `bootstrap.py` | `sdk_tracing(settings: Settings) -> anthropic.OpenTelemetryOptions \| Literal[False]` | The SDK's own spans: off without telemetry; prompts recorded only if asked. |
| `prices` | `bootstrap.py` | `prices(settings: Settings) -> Mapping[str, Price]` | Price table for cost metrics. |
| `instrument` | `bootstrap.py` | `instrument(model: ChatModel, settings: Settings) -> ChatModel` | Add tracing and metrics to ``model``. |
| `claude_chain` | `bootstrap.py` | `claude_chain(settings: Settings, client: anthropic.Anthropic \| None) -> ChatModel` | Fallback chain over the configured Claude models. |
| `offline_model` | `bootstrap.py` | `offline_model(settings: Settings, client: anthropic.Anthropic \| None) -> ChatModel` | Deterministic extractive model; no key or network needed. |
| `build_chat_model` | `bootstrap.py` | `build_chat_model(settings: Settings, client: anthropic.Anthropic \| None = None) -> ChatModel` | The configured provider's chat model. |
| `build_container` | `bootstrap.py` | `build_container(settings: Settings \| None = None, client: anthropic.Anthropic \| None = None) -> Container` | Wire everything and index the help center. Tests may pass a mock-backed client. |
| `env` | `config.py` | `env(name: str, default: str) -> str` | Read ``APP_<name>`` with a default. |
| `current_context` | `logging_config.py` | `current_context() -> Mapping[str, object]` | Return the fields bound by the enclosing ``log_context`` blocks. |
| `log_context` | `logging_config.py` | `log_context(**fields: object) -> Iterator[None]` | Attach ``fields`` to every record logged inside the block. |
| `extra_fields` | `logging_config.py` | `extra_fields(record: logging.LogRecord) -> dict[str, Any]` | Return the custom fields attached to ``record`` via ``extra`` or context. |
| `redact_text` | `logging_config.py` | `redact_text(text: str) -> str` | Replace secret values in ``text`` with ``REDACTED``. |
| `configure_logging` | `logging_config.py` | `configure_logging(*, level: str = 'INFO', json_output: bool = True, service: str \| None = None, quiet_loggers: Mapping[str, str] \| None = None) -> None` | Configure the root logger once, at process start-up. |
<!-- pycraft:end api -->

## How it works

`build_container` builds the retrieval stores, indexes the help-centre
Markdown files, builds the chat model for the configured provider and
returns a `Container` with the use cases. `Container.agent()` builds a
fresh `SupportAgent` per conversation that shares the container's stores.

```mermaid
flowchart TD
    env(["APP_* environment variables"]) --> settings["Settings.from_env()"]
    settings --> observe["configure_observability(): logging + OpenTelemetry"]
    settings --> stores["HashingEmbedder, InMemoryVectorStore, BM25Index"]
    stores --> index["IngestDocuments.execute(load_markdown(docs_dir))"]
    settings --> provider{"PROVIDERS[llm_provider]"}
    provider -- anthropic --> chain["claude_chain(): fallback over breaker over instrumented Claude models"]
    provider -- offline --> offline["offline_model(): instrumented ExtractiveChatModel"]
    provider -- unknown --> error["ValueError: unknown LLM provider"]
    chain --> container
    offline --> container
    index --> container(["Container: answer_question, ingest, tickets, agent()"])
```

### Scenarios

**Process start with telemetry.** The CLI and the API configure logging and
telemetry before the first model call, and flush spans on exit.

```mermaid
sequenceDiagram
    participant Entry as cli.main or api.main
    participant Boot as bootstrap
    participant OTel as setup_telemetry
    participant SDK as anthropic.Anthropic
    Entry->>Boot: configure_observability(settings)
    Boot->>OTel: exporter console or otlp
    OTel-->>Boot: Telemetry
    Entry->>Boot: build_container(settings)
    Boot->>SDK: build_client(): timeout, max_retries, open_telemetry
    Boot-->>Entry: Container
    Note over Entry: on exit, Telemetry.shutdown() flushes spans
```

**Invalid configuration fails at start-up.**

```mermaid
sequenceDiagram
    participant Entry as entry point
    participant Boot as bootstrap
    Entry->>Boot: build_container(settings)
    alt APP_LLM_PROVIDER not in PROVIDERS
        Boot-->>Entry: ValueError unknown LLM provider
    else APP_TRACE_CONTENT not metadata_only or content
        Boot-->>Entry: ValueError
    else valid
        Boot-->>Entry: Container
    end
```

Prompt text is recorded in traces only with `APP_TRACE_CONTENT=content`;
the default records metadata only, because prompts can hold personal data.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `support_assistant.application`, `support_assistant.domain`, `support_assistant.infrastructure`

**Used by:** `support_assistant.interfaces`, `support_assistant.interfaces.api`

**Third-party libraries:** `anthropic`, `opentelemetry`

```mermaid
flowchart LR
    support_assistant["support_assistant"]:::current
    support_assistant --> support_assistant_application["support_assistant.application"]
    support_assistant --> support_assistant_domain["support_assistant.domain"]
    support_assistant --> support_assistant_infrastructure["support_assistant.infrastructure"]
    support_assistant_interfaces["support_assistant.interfaces"] --> support_assistant
    support_assistant_interfaces_api["support_assistant.interfaces.api"] --> support_assistant
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from support_assistant.bootstrap import build_container
from support_assistant.config import Settings

container = build_container(Settings())  # offline provider, bundled help-centre docs
answer = container.answer_question.execute("How long does a refund take?")
print(answer.status, answer.citations[0].document_id)  # answered refunds
```

Use Claude instead: `APP_LLM_PROVIDER=anthropic` with credentials from
`ant auth login` or `ANTHROPIC_API_KEY`; `APP_LLM_MODELS` sets the fallback
order.
