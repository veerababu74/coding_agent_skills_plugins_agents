# `order_pricing`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Top-level modules of the order-pricing service: configuration, the
composition root and logging setup. Everything else is in the layer
packages (`domain`, `application`, `infrastructure`, `interfaces`).

`bootstrap.py` is the **composition root**: the only place that picks
concrete classes (which repository, which clock, which event subscribers)
and wires them into the use cases. The CLI, the HTTP API and the tests all
get a ready `Container` from `build_container`, so swapping storage or adding
a subscriber is a change in one function. `config.py` turns `APP_*`
environment variables into an immutable `Settings`; `logging_config.py`
configures structured logging once per process and carries request ids
through `log_context`.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Reference implementation: order pricing with SOLID and common design patterns. |
| `bootstrap.py` | Composition root: the single place where concrete implementations are chosen. |
| `config.py` | Typed application settings loaded once from the environment. |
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
        +clock: Clock
        +orders: OrderRepository
        +place_order: PlaceOrder
        +order_queries: OrderQueries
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
        +orders_file: Path
        +database_url: str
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
    Container --> Clock : clock
    Container --> OrderQueries : order_queries
    Container --> OrderRepository : orders
    Container --> PlaceOrder : place_order
    Container --> Settings : settings
    Settings --> Environment : environment
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `Container`

*dataclass* in `bootstrap.py`

Fully wired application objects handed to the interfaces layer.

**Create:** `Container(settings: Settings, clock: Clock, orders: OrderRepository, place_order: PlaceOrder, order_queries: OrderQueries)`

### `Environment`

*enum* in `config.py` · bases: `StrEnum`

Deployment environments.

**Values:** `DEVELOPMENT`, `TEST`, `PRODUCTION`

### `Settings`

*dataclass* in `config.py`

Immutable configuration.

**Create:** `Settings(environment: Environment = Environment.DEVELOPMENT, log_level: str = 'INFO', log_json: bool = False, service_name: str = 'order-pricing', orders_file: Path | None = None, database_url: str | None = None)`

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
| `configure_logging` | `bootstrap.py` | `configure_logging(settings: Settings) -> None` | Configure process-wide logging once, at startup. |
| `build_orders_repository` | `bootstrap.py` | `build_orders_repository(settings: Settings) -> OrderRepository` | Choose the storage adapter from configuration: SQL, JSON file or memory. |
| `build_container` | `bootstrap.py` | `build_container(settings: Settings \| None = None) -> Container` | Wire the application. Tests can pass their own settings or build fakes directly. |
| `current_context` | `logging_config.py` | `current_context() -> Mapping[str, object]` | Return the fields bound by the enclosing ``log_context`` blocks. |
| `log_context` | `logging_config.py` | `log_context(**fields: object) -> Iterator[None]` | Attach ``fields`` to every record logged inside the block. |
| `extra_fields` | `logging_config.py` | `extra_fields(record: logging.LogRecord) -> dict[str, Any]` | Return the custom fields attached to ``record`` via ``extra`` or context. |
| `redact_text` | `logging_config.py` | `redact_text(text: str) -> str` | Replace secret values in ``text`` with ``REDACTED``. |
| `configure_logging` | `logging_config.py` | `configure_logging(*, level: str = 'INFO', json_output: bool = True, service: str \| None = None, quiet_loggers: Mapping[str, str] \| None = None) -> None` | Configure the root logger once, at process start-up. |
<!-- pycraft:end api -->

## How it works

`build_container` reads `Settings` (from the environment unless the caller
passes its own), chooses the repository (`SqlAlchemyOrderRepository` when
`APP_DATABASE_URL` is set, else `JsonFileOrderRepository` when
`APP_ORDERS_FILE` is set, otherwise `InMemoryOrderRepository`), subscribes
the audit-log handler to the event bus, and builds the two use cases.

```mermaid
flowchart TD
    env(["APP_* environment variables"]) --> settings["Settings.from_env()"]
    settings --> db{"database_url set?"}
    db -- yes --> sql["build_engine + SqlAlchemyOrderRepository"]
    db -- no --> choose{"orders_file set?"}
    choose -- yes --> json["JsonFileOrderRepository(path)"]
    choose -- no --> memory["InMemoryOrderRepository()"]
    sql --> wire
    json --> wire
    memory --> wire["build_container()"]
    clock["SystemClock()"] --> wire
    bus["InMemoryEventBus + log_order_placed"] --> wire
    wire --> container(["Container: place_order, order_queries"])
```

### Scenarios

**Startup (API process).** `main.serve` configures logging from the
settings, then uvicorn imports the app built by `create_app`, which asks
`build_container` for its dependencies.

```mermaid
sequenceDiagram
    participant Main as interfaces.api.main.serve
    participant Boot as bootstrap
    participant Config as Settings
    participant App as create_app
    Main->>Config: Settings.from_env()
    Main->>Boot: configure_logging(settings)
    Main->>App: create_app()
    App->>Boot: build_container()
    Boot->>Config: Settings.from_env()
    Boot-->>App: Container
    App-->>Main: FastAPI app (routes, middleware, error handlers)
```

**Invalid configuration.** An unknown `APP_ENV` value fails fast at
startup instead of running with surprising defaults.

```mermaid
sequenceDiagram
    participant Boot as build_container
    participant Config as Settings.from_env
    Boot->>Config: read APP_ENV
    alt known environment
        Config-->>Boot: Settings
    else unknown value
        Config-->>Boot: ValueError
        Note over Boot: the process exits before serving requests
    end
```

**Logging context.** Inside `log_context(request_id=...)` every log line,
in any module, carries the request id; `RedactingFilter` masks secrets
before a line is written.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing.application`, `order_pricing.domain`, `order_pricing.infrastructure`, `order_pricing.infrastructure.sql`

**Used by:** `order_pricing.interfaces`, `order_pricing.interfaces.api`

**Third-party libraries:** none

```mermaid
flowchart LR
    order_pricing["order_pricing"]:::current
    order_pricing --> order_pricing_application["order_pricing.application"]
    order_pricing --> order_pricing_domain["order_pricing.domain"]
    order_pricing --> order_pricing_infrastructure["order_pricing.infrastructure"]
    order_pricing --> order_pricing_infrastructure_sql["order_pricing.infrastructure.sql"]
    order_pricing_interfaces["order_pricing.interfaces"] --> order_pricing
    order_pricing_interfaces_api["order_pricing.interfaces.api"] --> order_pricing
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

Build the application with explicit settings (tests do this too) and place
an order:

```python
from decimal import Decimal

from order_pricing.application.commands import OrderLineInput, PlaceOrderCommand
from order_pricing.bootstrap import build_container
from order_pricing.config import Settings

container = build_container(Settings())  # in-memory storage
order = container.place_order.execute(
    PlaceOrderCommand(
        customer_id="c-1",
        lines=(OrderLineInput(sku="BOOK", unit_price=Decimal("12.50"), quantity=2),),
    )
)
print(order.totals.total)  # 25.00
```

Bind a request id to every log line written inside a block:

```python
import logging

from order_pricing.logging_config import configure_logging, log_context

configure_logging(level="INFO", json_output=True, service="demo")
with log_context(request_id="req-42"):
    logging.getLogger("demo").info("handled")  # the line carries request_id=req-42
```
