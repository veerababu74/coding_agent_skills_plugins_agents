# `order_pricing.infrastructure`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Adapters that implement the domain ports with real technology. Each one can
be replaced without touching the domain or the use cases; `bootstrap`
decides which one runs.

| Port | Adapter | Notes |
|---|---|---|
| `OrderRepository` | `InMemoryOrderRepository` | Default; tests and local runs. |
| `OrderRepository` | `JsonFileOrderRepository` | `APP_ORDERS_FILE`; atomic rewrite via a temp file. |
| `OrderRepository` | `SqlAlchemyOrderRepository` | `APP_DATABASE_URL`; SQLAlchemy 2.x, Alembic migrations (`infrastructure.sql`). |
| `Clock` | `SystemClock` | Timezone-aware UTC time. |
| `EventPublisher` | `InMemoryEventBus` | Synchronous fan-out; one failing handler doesn't stop the others. |

`log_order_placed` is an example subscriber that writes an audit log line.
All three repositories pass the same contract tests
(`tests/integration/test_order_repository_contract.py`). A message-queue
publisher would be one more class here plus one line in `bootstrap`.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Adapters that implement the domain ports: in-memory repositories, clock, event bus. |
| `clock.py` | System implementations of generic ports. |
| `events.py` | In-process event bus (Observer pattern). |
| `repositories.py` | Order repository adapters (Repository pattern). |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class SystemClock {
        +now() datetime
    }
    class InMemoryEventBus {
        +subscribe(handler) None
        +publish(event) None
    }
    class InMemoryOrderRepository {
        +add(order) None
        +get(order_id) Order
        +list_all() Iterator~Order~
    }
    class JsonFileOrderRepository {
        +add(order) None
        +get(order_id) Order
        +list_all() Iterator~Order~
    }
    Clock <|.. SystemClock
    EventPublisher <|.. InMemoryEventBus
    OrderReader <|.. InMemoryOrderRepository
    OrderReader <|.. JsonFileOrderRepository
    OrderWriter <|.. InMemoryOrderRepository
    OrderWriter <|.. JsonFileOrderRepository
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `SystemClock`

*class* in `clock.py`

Real wall-clock time in UTC.

**Create:** `SystemClock()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `now` | method | `now() -> datetime` | Return the current UTC time. |

### `InMemoryEventBus`

*class* in `events.py`

Delivers events synchronously to subscribed handlers.

**Create:** `InMemoryEventBus()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `subscribe` | method | `subscribe(handler: OrderPlacedHandler) -> None` | Register ``handler`` for every future ``OrderPlaced`` event. |
| `publish` | method | `publish(event: OrderPlaced) -> None` | Call every handler with ``event``. |

### `InMemoryOrderRepository`

*class* in `repositories.py`

Process-local storage. Used in tests and for quick demos.

**Create:** `InMemoryOrderRepository()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `add` | method | `add(order: Order) -> None` | Store the order. |
| `get` | method | `get(order_id: OrderId) -> Order` | Return the order or raise ``OrderNotFoundError``. |
| `list_all` | method | `list_all() -> Iterator[Order]` | Iterate over stored orders, oldest first. |

### `JsonFileOrderRepository`

*class* in `repositories.py`

Stores orders in a JSON file. Swap for a SQL adapter without touching other layers.

**Create:** `JsonFileOrderRepository(path: Path)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `add` | method | `add(order: Order) -> None` | Append the order and rewrite the file atomically. |
| `get` | method | `get(order_id: OrderId) -> Order` | Return the order or raise ``OrderNotFoundError``. |
| `list_all` | method | `list_all() -> Iterator[Order]` | Iterate over stored orders, oldest first. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `log_order_placed` | `events.py` | `log_order_placed(event: OrderPlaced) -> None` | Example subscriber: audit log of placed orders. |
<!-- pycraft:end api -->

## How it works

The JSON repository loads the whole file, changes one record and writes the
file back through a temporary file and `replace`, so a crash mid-write
never leaves a half-written file. Read and write failures become
`InfrastructureError`, which callers treat as a server fault, not a client
mistake.

```mermaid
flowchart TD
    add(["add(order)"]) --> load["_load(): read and parse the file"]
    load -- missing file --> empty["start from {}"]
    load -- unreadable or bad JSON --> infra["InfrastructureError"]
    empty --> put["records[order.id] = serialized order"]
    load --> put
    put --> tmp["write orders.tmp"]
    tmp --> swap["tmp.replace(orders.json): atomic"]
    swap -- OSError --> infra
    swap --> done(["stored"])
```

### Scenarios

**Event fan-out with a failing subscriber.**

```mermaid
sequenceDiagram
    participant UC as PlaceOrder
    participant Bus as InMemoryEventBus
    participant Audit as log_order_placed
    participant Other as another handler
    UC->>Bus: publish(OrderPlaced)
    Bus->>Audit: handler(event)
    Audit-->>Bus: ok
    Bus->>Other: handler(event)
    alt handler raises
        Other-->>Bus: exception
        Note over Bus: logged with order_id, delivery continues
    end
    Bus-->>UC: returns normally
```

**Order not found.**

```mermaid
sequenceDiagram
    participant Q as OrderQueries
    participant Repo as JsonFileOrderRepository
    Q->>Repo: get(order_id)
    alt record exists
        Repo-->>Q: Order
    else no record
        Repo-->>Q: OrderNotFoundError
        Note over Q: the API maps it to 404
    end
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing.domain`

**Used by:** `order_pricing`

**Third-party libraries:** none

```mermaid
flowchart LR
    order_pricing_infrastructure["order_pricing.infrastructure"]:::current
    order_pricing_infrastructure --> order_pricing_domain["order_pricing.domain"]
    order_pricing["order_pricing"] --> order_pricing_infrastructure
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
import tempfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from order_pricing.domain.errors import OrderNotFoundError
from order_pricing.domain.models import CustomerId, Order, OrderLine, PricedTotals
from order_pricing.infrastructure.repositories import JsonFileOrderRepository

repository = JsonFileOrderRepository(Path(tempfile.mkdtemp()) / "orders.json")
line = OrderLine(sku="PEN", unit_price=Decimal("2"), quantity=1)
order = Order.place(
    customer_id=CustomerId("c-1"),
    lines=(line,),
    totals=PricedTotals(subtotal=Decimal("2.00"), discount=Decimal("0.00")),
    placed_at=datetime.now(UTC),
    discount_name="none",
)
repository.add(order)
print(repository.get(order.id) == order)  # True

try:
    repository.get("missing")
except OrderNotFoundError as error:
    print(error)  # Order 'missing' not found
```
