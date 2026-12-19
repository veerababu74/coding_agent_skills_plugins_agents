# `order_pricing.domain`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The business rules of order pricing, in plain Python with no framework or
I/O. Everything else depends on this package; it depends on nothing.

- **Models** (`models.py`): `OrderLine`, `PricedTotals` and `Order` are
  frozen dataclasses that validate themselves on construction, so an invalid
  line or an empty order cannot exist. Money is `Decimal`, rounded half-up
  to cents by `to_money`.
- **Discounts** (`discounts.py`): the **Strategy** pattern. Each policy
  (`NoDiscount`, `PercentageDiscount`, `FixedAmountDiscount`,
  `BulkDiscount`) satisfies the `DiscountPolicy` protocol, and the
  **Factory** `create_discount_policy` builds one from a name and string
  parameters. A new discount is one class plus one registry entry; no
  `if/elif` chain to edit (Open/Closed).
- **Ports** (`ports.py`): the protocols the outside world implements:
  `Clock`, `OrderReader`, `OrderWriter`, `OrderRepository`,
  `EventPublisher`. Readers and writers are split so read-only code can't
  write (Interface Segregation).
- **Events and errors**: `OrderPlaced` is announced after an order is
  stored; every intentional error derives from `AppError`, and business-rule
  violations from `DomainError`, which the interfaces map to 4xx responses
  or exit code 2.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Business rules. Must not import from other layers or any framework. |
| `discounts.py` | Discount policies (Strategy pattern) and their registry (Factory pattern). |
| `errors.py` | Error hierarchy: every intentional error derives from ``AppError``. |
| `events.py` | Domain events: facts about things that happened, published after the fact. |
| `models.py` | Core entities and value objects for orders. |
| `ports.py` | Abstractions the domain and application layers depend on. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class DiscountPolicy {
        <<interface>>
        +name: str
        +discount_for(lines) Decimal
    }
    class NoDiscount {
        <<dataclass>>
        +name: str
        +discount_for(lines) Decimal
    }
    class PercentageDiscount {
        <<dataclass>>
        +percent: Decimal
        +name: str
        +discount_for(lines) Decimal
    }
    class FixedAmountDiscount {
        <<dataclass>>
        +amount: Decimal
        +name: str
        +discount_for(lines) Decimal
    }
    class BulkDiscount {
        <<dataclass>>
        +min_quantity: int
        +percent: Decimal
        +name: str
        +discount_for(lines) Decimal
    }
    class AppError {
        <<exception>>
    }
    class DomainError {
        <<exception>>
    }
    class InvalidOrderLineError {
        <<exception>>
    }
    class EmptyOrderError {
        <<exception>>
    }
    class OrderNotFoundError {
        <<exception>>
    }
    class UnknownDiscountError {
        <<exception>>
    }
    class InvalidDiscountError {
        <<exception>>
    }
    class InfrastructureError {
        <<exception>>
    }
    class OrderPlaced {
        <<dataclass>>
        +order_id: OrderId
        +customer_id: CustomerId
        +total: Decimal
    }
    class OrderLine {
        <<dataclass>>
        +sku: str
        +unit_price: Decimal
        +quantity: int
        +subtotal: Decimal
    }
    class PricedTotals {
        <<dataclass>>
        +subtotal: Decimal
        +discount: Decimal
        +total: Decimal
    }
    class Order {
        <<dataclass>>
        +id: OrderId
        +customer_id: CustomerId
        +lines: tuple
        +totals: PricedTotals
        +placed_at: datetime
        +discount_name: str
        +new_id() OrderId
        +place(customer_id, lines, totals, placed_at, discount_name) Self
        +total_quantity: int
    }
    class Clock {
        <<interface>>
        +now() datetime
    }
    class OrderReader {
        <<interface>>
        +get(order_id) Order
        +list_all() Iterator~Order~
    }
    class OrderWriter {
        <<interface>>
        +add(order) None
    }
    class OrderRepository {
        <<interface>>
    }
    class EventPublisher {
        <<interface>>
        +publish(event) None
    }
    AppError <|-- DomainError
    AppError <|-- InfrastructureError
    Clock <|.. SystemClock
    DiscountPolicy <|.. BulkDiscount
    DiscountPolicy <|.. FixedAmountDiscount
    DiscountPolicy <|.. NoDiscount
    DiscountPolicy <|.. PercentageDiscount
    DomainError <|-- EmptyOrderError
    DomainError <|-- InvalidDiscountError
    DomainError <|-- InvalidOrderLineError
    DomainError <|-- OrderNotFoundError
    DomainError <|-- UnknownDiscountError
    EventPublisher <|.. InMemoryEventBus
    Order --> OrderLine : lines
    Order --> PricedTotals : totals
    OrderReader <|-- OrderRepository
    OrderReader <|.. InMemoryOrderRepository
    OrderReader <|.. JsonFileOrderRepository
    OrderReader <|.. SqlAlchemyOrderRepository
    OrderWriter <|-- OrderRepository
    OrderWriter <|.. InMemoryOrderRepository
    OrderWriter <|.. JsonFileOrderRepository
    OrderWriter <|.. SqlAlchemyOrderRepository
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `DiscountPolicy`

*Protocol (port)* in `discounts.py` · bases: `Protocol`

Strategy: computes the discount for a set of order lines.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `name` | property | `name() -> str` | Stable identifier stored with the order. |
| `discount_for` | method | `discount_for(lines: tuple[OrderLine, ...]) -> Decimal` | Return the discount amount (>= 0) for the given lines. |

### `NoDiscount`

*dataclass* in `discounts.py`

Default policy: full price.

**Create:** `NoDiscount(name: str = 'none')`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `discount_for` | method | `discount_for(lines: tuple[OrderLine, ...]) -> Decimal` | Always zero. |

### `PercentageDiscount`

*dataclass* in `discounts.py`

A percentage off the whole order.

**Create:** `PercentageDiscount(percent: Decimal, name: str = 'percentage')`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `discount_for` | method | `discount_for(lines: tuple[OrderLine, ...]) -> Decimal` | Percentage of the subtotal, rounded to cents. |

### `FixedAmountDiscount`

*dataclass* in `discounts.py`

A fixed amount off, capped at the subtotal.

**Create:** `FixedAmountDiscount(amount: Decimal, name: str = 'fixed')`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `discount_for` | method | `discount_for(lines: tuple[OrderLine, ...]) -> Decimal` | The fixed amount, never more than the subtotal. |

### `BulkDiscount`

*dataclass* in `discounts.py`

A percentage off lines whose quantity reaches a threshold.

**Create:** `BulkDiscount(min_quantity: int, percent: Decimal, name: str = 'bulk')`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `discount_for` | method | `discount_for(lines: tuple[OrderLine, ...]) -> Decimal` | Discount only the qualifying lines. |

### `AppError`

*exception* in `errors.py` · bases: `Exception`

Root of all errors this application raises on purpose.

**Create:** `AppError()`

### `DomainError`

*exception* in `errors.py` · bases: `AppError`

A business rule was violated.

**Create:** `DomainError()`

### `InvalidOrderLineError`

*exception* in `errors.py` · bases: `DomainError`

An order line has an invalid price or quantity.

**Create:** `InvalidOrderLineError()`

### `EmptyOrderError`

*exception* in `errors.py` · bases: `DomainError`

An order must contain at least one line.

**Create:** `EmptyOrderError()`

### `OrderNotFoundError`

*exception* in `errors.py` · bases: `DomainError`

No order exists with the requested id.

**Create:** `OrderNotFoundError(order_id: str)`

### `UnknownDiscountError`

*exception* in `errors.py` · bases: `DomainError`

The requested discount kind is not registered.

**Create:** `UnknownDiscountError(kind: str)`

### `InvalidDiscountError`

*exception* in `errors.py` · bases: `DomainError`

Discount parameters are missing or out of range.

**Create:** `InvalidDiscountError()`

### `InfrastructureError`

*exception* in `errors.py` · bases: `AppError`

An external system (DB, network, filesystem) failed.

**Create:** `InfrastructureError()`

### `OrderPlaced`

*dataclass* in `events.py`

An order was successfully placed and stored.

**Create:** `OrderPlaced(order_id: OrderId, customer_id: CustomerId, total: Decimal)`

### `OrderLine`

*dataclass* in `models.py`

One product line in an order. Immutable and always valid.

**Create:** `OrderLine(sku: str, unit_price: Decimal, quantity: int)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `subtotal` | property | `subtotal() -> Decimal` | Price of this line before discounts. |

### `PricedTotals`

*dataclass* in `models.py`

Result of pricing an order.

**Create:** `PricedTotals(subtotal: Decimal, discount: Decimal)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `total` | property | `total() -> Decimal` | Amount the customer pays; never negative. |

### `Order`

*dataclass* in `models.py`

A placed order with its priced totals.

**Create:** `Order(id: OrderId, customer_id: CustomerId, lines: tuple[OrderLine, ...], totals: PricedTotals, placed_at: datetime, discount_name: str = field(default='none'))`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `new_id` | classmethod | `new_id() -> OrderId` | Generate a unique order id. |
| `place` | classmethod | `place(*, customer_id: CustomerId, lines: tuple[OrderLine, ...], totals: PricedTotals, placed_at: datetime, discount_name: str) -> Self` | Create a new order, enforcing that it is not empty. |
| `total_quantity` | property | `total_quantity() -> int` | Number of items across all lines. |

### `Clock`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Source of the current time, injectable for deterministic tests.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `now` | method | `now() -> datetime` | Return the current timezone-aware time. |

### `OrderReader`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Read access to stored orders.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `get` | method | `get(order_id: OrderId) -> Order` | Return the order or raise ``OrderNotFoundError``. |
| `list_all` | method | `list_all() -> Iterator[Order]` | Iterate over all orders, oldest first (by ``placed_at``, then ``id``). |

### `OrderWriter`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Write access to stored orders.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `add` | method | `add(order: Order) -> None` | Persist a new order. |

### `OrderRepository`

*Protocol (port)* in `ports.py` · bases: `OrderReader`, `OrderWriter`, `Protocol`

Full repository: read and write.

### `EventPublisher`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Publishes domain events to interested subscribers.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `publish` | method | `publish(event: OrderPlaced) -> None` | Deliver the event to every subscriber. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `available_discounts` | `discounts.py` | `available_discounts() -> tuple[str, ...]` | Names accepted by ``create_discount_policy``. |
| `create_discount_policy` | `discounts.py` | `create_discount_policy(kind: str, params: Mapping[str, str] \| None = None) -> DiscountPolicy` | Build a discount policy from configuration or user input. |
| `to_money` | `models.py` | `to_money(amount: Decimal) -> Decimal` | Round an amount to cents using commercial rounding. |
| `subtotal_of` | `models.py` | `subtotal_of(lines: tuple[OrderLine, ...]) -> Decimal` | Sum of line subtotals. |
<!-- pycraft:end api -->

## How it works

Pricing is a pure function of the lines and the policy: subtotal is the sum
of line subtotals, the policy computes the discount, and
`PricedTotals.total` subtracts it, never going below zero.

```mermaid
flowchart TD
    input(["kind + params, raw lines"]) --> factory["create_discount_policy(kind, params)"]
    factory --> known{"kind registered?"}
    known -- no --> unknown["UnknownDiscountError"]
    known -- yes --> build["builder validates params"]
    build -- invalid --> invalid["InvalidDiscountError"]
    build -- ok --> policy["DiscountPolicy"]
    input --> lines["OrderLine(...) validates itself"]
    lines -- bad price or quantity --> badline["InvalidOrderLineError"]
    lines --> subtotal["subtotal_of(lines)"]
    policy --> discount["policy.discount_for(lines)"]
    subtotal --> totals["PricedTotals(subtotal, discount)"]
    discount --> totals
    totals --> place["Order.place(...)"]
    place -- no lines --> empty["EmptyOrderError"]
    place --> order(["Order with total = max(subtotal - discount, 0)"])
```

### Scenarios

**Bulk discount applies to qualifying lines only.**

```mermaid
sequenceDiagram
    participant Caller
    participant Policy as BulkDiscount(min_quantity=10, percent=5)
    Caller->>Policy: discount_for(lines)
    Note over Policy: keep lines with quantity >= 10
    Policy->>Policy: subtotal_of(qualifying) x 5 / 100
    Policy-->>Caller: Decimal discount, rounded to cents
```

**Invalid discount parameters.**

```mermaid
sequenceDiagram
    participant Caller
    participant Factory as create_discount_policy
    Caller->>Factory: ("percentage", {"percent": "150"})
    Factory->>Factory: PercentageDiscount(percent=150)
    alt percent within 0..100
        Factory-->>Caller: PercentageDiscount
    else out of range or missing or not a number
        Factory-->>Caller: InvalidDiscountError
    end
```

**Discount larger than the subtotal.** `FixedAmountDiscount(amount=50)`
on a 30.00 order gives `discount=50.00`, and `PricedTotals.total` clamps the
amount to `0.00`: customers are never paid to order.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** nothing else in this project

**Used by:** `order_pricing`, `order_pricing.application`, `order_pricing.infrastructure`, `order_pricing.infrastructure.sql`, `order_pricing.interfaces`, `order_pricing.interfaces.api`, `order_pricing.interfaces.api.routes`

**Third-party libraries:** none

```mermaid
flowchart LR
    order_pricing_domain["order_pricing.domain"]:::current
    order_pricing["order_pricing"] --> order_pricing_domain
    order_pricing_application["order_pricing.application"] --> order_pricing_domain
    order_pricing_infrastructure["order_pricing.infrastructure"] --> order_pricing_domain
    order_pricing_infrastructure_sql["order_pricing.infrastructure.sql"] --> order_pricing_domain
    order_pricing_interfaces["order_pricing.interfaces"] --> order_pricing_domain
    order_pricing_interfaces_api["order_pricing.interfaces.api"] --> order_pricing_domain
    order_pricing_interfaces_api_routes["order_pricing.interfaces.api.routes"] --> order_pricing_domain
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from datetime import UTC, datetime
from decimal import Decimal

from order_pricing.domain.discounts import create_discount_policy
from order_pricing.domain.errors import InvalidDiscountError
from order_pricing.domain.models import CustomerId, Order, OrderLine, PricedTotals, subtotal_of

lines = (
    OrderLine(sku="PEN", unit_price=Decimal("1.20"), quantity=10),
    OrderLine(sku="BOOK", unit_price=Decimal("12.50"), quantity=1),
)
policy = create_discount_policy("bulk", {"min_quantity": "10", "percent": "5"})
totals = PricedTotals(subtotal=subtotal_of(lines), discount=policy.discount_for(lines))
order = Order.place(
    customer_id=CustomerId("c-1"),
    lines=lines,
    totals=totals,
    placed_at=datetime.now(UTC),
    discount_name=policy.name,
)
print(totals.subtotal, totals.discount, totals.total)  # 24.50 0.60 23.90

try:
    create_discount_policy("percentage", {"percent": "150"})
except InvalidDiscountError as error:
    print(error)  # Percent must be between 0 and 100, got 150
```
