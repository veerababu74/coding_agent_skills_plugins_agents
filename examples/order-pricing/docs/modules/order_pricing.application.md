# `order_pricing.application`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Use cases: the operations the outside world can ask for. They orchestrate
the domain through its ports and hold no business rules themselves, so the
same use case serves the HTTP API, the CLI and the tests.

- **Write side**: `PlaceOrder` takes a `PlaceOrderCommand` (plain input
  data, no framework types), builds and prices the order, stores it, and
  publishes `OrderPlaced`.
- **Read side**: `OrderQueries` fetches one order or a `Page` of orders. It
  depends only on `OrderReader`, so read code cannot write (Interface
  Segregation and a light CQRS split).

Collaborators arrive through constructors as protocols (Dependency
Inversion): `bootstrap` passes real adapters, tests pass fakes.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Use cases: commands and queries that orchestrate the domain through its ports. |
| `commands.py` | Input DTOs for use cases (Command pattern): validated, immutable requests. |
| `place_order.py` | Use case: price and place an order. |
| `queries.py` | Read-side use cases: fetching and paginating orders. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class OrderLineInput {
        <<dataclass>>
        +sku: str
        +unit_price: Decimal
        +quantity: int
    }
    class PlaceOrderCommand {
        <<dataclass>>
        +customer_id: str
        +lines: tuple
        +discount_kind: str
        +discount_params: Mapping
    }
    class PlaceOrder {
        +execute(command) Order
    }
    class Page {
        <<dataclass>>
        +items: tuple
        +limit: int
        +offset: int
        +has_more: bool
        +next_offset: int
    }
    class OrderQueries {
        +get(order_id) Order
        +page(limit, offset) Page
    }
    OrderQueries --> OrderReader : orders
    Page --> Order : items
    PlaceOrder --> Clock : clock
    PlaceOrder --> EventPublisher : events
    PlaceOrder --> OrderWriter : orders
    PlaceOrderCommand --> OrderLineInput : lines
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `OrderLineInput`

*dataclass* in `commands.py`

One requested line, as received from an interface.

**Create:** `OrderLineInput(sku: str, unit_price: Decimal, quantity: int)`

### `PlaceOrderCommand`

*dataclass* in `commands.py`

Request to price and place an order.

**Create:** `PlaceOrderCommand(customer_id: str, lines: tuple[OrderLineInput, ...], discount_kind: str = 'none', discount_params: Mapping[str, str] = field(default_factory=dict))`

### `PlaceOrder`

*class* in `place_order.py`

Orchestrates pricing, persistence and notification. Holds no business rules itself.

**Create:** `PlaceOrder(orders: OrderWriter, events: EventPublisher, clock: Clock)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `execute` | method | `execute(command: PlaceOrderCommand) -> Order` | Price, store and announce the order described by ``command``. |

### `Page`

*dataclass* in `queries.py`

One page of a collection, offset-paginated.

**Create:** `Page(items: tuple[Order, ...], limit: int, offset: int, has_more: bool)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `next_offset` | property | `next_offset() -> int \| None` | Offset of the following page, or ``None`` on the last page. |

### `OrderQueries`

*class* in `queries.py`

Read-only access to orders for the interfaces layer.

**Create:** `OrderQueries(orders: OrderReader)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `get` | method | `get(order_id: OrderId) -> Order` | Return one order or raise ``OrderNotFoundError``. |
| `page` | method | `page(*, limit: int, offset: int) -> Page` | Return up to ``limit`` orders starting at ``offset``. |
<!-- pycraft:end api -->

## How it works

`PlaceOrder.execute` turns command lines into `OrderLine`s, asks the
discount factory for the policy, prices the lines, creates the order with
the clock's time, writes it, then announces it. Validation errors surface
before anything is stored.

```mermaid
flowchart TD
    command(["PlaceOrderCommand"]) --> lines["build OrderLine per input line"]
    lines --> policy["create_discount_policy(kind, params)"]
    policy --> price["PricedTotals(subtotal_of(lines), policy.discount_for(lines))"]
    price --> place["Order.place(..., placed_at=clock.now())"]
    place --> store["orders.add(order)"]
    store --> publish["events.publish(OrderPlaced)"]
    publish --> result(["Order"])
```

### Scenarios

**Happy path.**

```mermaid
sequenceDiagram
    participant Caller as API or CLI
    participant UC as PlaceOrder
    participant Factory as create_discount_policy
    participant Clock
    participant Orders as OrderWriter
    participant Events as EventPublisher
    Caller->>UC: execute(command)
    UC->>Factory: (discount_kind, discount_params)
    Factory-->>UC: DiscountPolicy
    UC->>Clock: now()
    UC->>Orders: add(order)
    UC->>Events: publish(OrderPlaced)
    UC-->>Caller: Order
```

**Business rule violated.** Nothing is stored and no event is published.

```mermaid
sequenceDiagram
    participant Caller as API or CLI
    participant UC as PlaceOrder
    participant Orders as OrderWriter
    Caller->>UC: execute(command with quantity 0)
    alt line, order or discount invalid
        UC-->>Caller: DomainError (InvalidOrderLineError, EmptyOrderError, ...)
        Note over Caller: API returns 422 problem+json, CLI exits with 2
    else valid
        UC->>Orders: add(order)
        UC-->>Caller: Order
    end
```

**Storage fails.** An `InfrastructureError` from the repository propagates;
the event is not published, because publishing happens only after a
successful write.

**Pagination.** `OrderQueries.page` reads `limit + 1` orders to learn
whether another page exists without counting them all.

```mermaid
sequenceDiagram
    participant Caller
    participant Q as OrderQueries
    participant Reader as OrderReader
    Caller->>Q: page(limit=20, offset=40)
    alt limit outside 1..100 or offset negative
        Q-->>Caller: ValueError
    else valid window
        Q->>Reader: list_all()
        Reader-->>Q: iterator of orders
        Q->>Q: take orders 40..60 (21 items)
        Q-->>Caller: Page(items=20, has_more=true, next_offset=60)
    end
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing.domain`

**Used by:** `order_pricing`, `order_pricing.interfaces`, `order_pricing.interfaces.api`, `order_pricing.interfaces.api.routes`

**Third-party libraries:** none

```mermaid
flowchart LR
    order_pricing_application["order_pricing.application"]:::current
    order_pricing_application --> order_pricing_domain["order_pricing.domain"]
    order_pricing["order_pricing"] --> order_pricing_application
    order_pricing_interfaces["order_pricing.interfaces"] --> order_pricing_application
    order_pricing_interfaces_api["order_pricing.interfaces.api"] --> order_pricing_application
    order_pricing_interfaces_api_routes["order_pricing.interfaces.api.routes"] --> order_pricing_application
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

The use case runs with any objects that satisfy the ports, which is how the
unit tests work:

```python
from datetime import UTC, datetime
from decimal import Decimal

from order_pricing.application.commands import OrderLineInput, PlaceOrderCommand
from order_pricing.application.place_order import PlaceOrder
from order_pricing.application.queries import OrderQueries
from order_pricing.domain.events import OrderPlaced
from order_pricing.infrastructure.repositories import InMemoryOrderRepository


class FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


class ListPublisher:
    def __init__(self) -> None:
        self.events: list[OrderPlaced] = []

    def publish(self, event: OrderPlaced) -> None:
        self.events.append(event)


orders, events = InMemoryOrderRepository(), ListPublisher()
place_order = PlaceOrder(orders=orders, events=events, clock=FixedClock())
order = place_order.execute(
    PlaceOrderCommand(
        customer_id="c-1",
        lines=(OrderLineInput(sku="BOOK", unit_price=Decimal("10"), quantity=3),),
        discount_kind="percentage",
        discount_params={"percent": "10"},
    )
)
print(order.totals.total, len(events.events))  # 27.00 1
print(OrderQueries(orders).page(limit=10, offset=0).has_more)  # False
```
