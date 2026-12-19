# `order_pricing.infrastructure.sql`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

SQL storage for orders with SQLAlchemy 2.x. `SqlAlchemyOrderRepository`
implements the domain's `OrderRepository` port (Repository pattern), so the
use cases never see SQL. `bootstrap` builds it when `APP_DATABASE_URL` is set;
the same code runs on SQLite (local, tests) and PostgreSQL (production,
`postgres` extra with psycopg 3).

The package is split by reason to change:

* `tables.py`: **storage models** (`OrderRecord`, `OrderLineRecord`) in the
  typed 2.x style, `Mapped[...]` plus `mapped_column`. They are not the
  domain models: rows can gain columns, indexes or a version counter without
  touching `domain`. A naming convention gives every constraint a stable name
  so migrations can drop or rename it.
* `database.py`: **engine and session factory**, created once per process.
  Pool settings for server databases (`pool_pre_ping`, `pool_recycle`) and
  `PRAGMA foreign_keys=ON` for SQLite.
* `repository.py`: **the adapter**: one short transaction per call, rows to
  domain mapping, and `SQLAlchemyError` turned into `InfrastructureError`.

The schema is owned by **Alembic** (`migrations/`), never by
`create_all` in application code. `make migration m="..."` autogenerates a
revision, `make migrate` applies it, and a test fails when the models and the
migrations disagree.

Design rules shown here: money is `Numeric(12, 2)` (never `Float`); times
are timezone-aware (`UtcDateTime` rejects naive values); relationships use
`lazy="raise"` so a missing eager load fails loudly instead of firing one
query per row; optimistic locking through `version_id_col`.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | SQL storage with SQLAlchemy 2.x: tables, engine and session factory, repository. |
| `database.py` | Engine and session factory: created once per process in the composition root. |
| `repository.py` | ``OrderRepository`` on a relational database (Repository pattern). |
| `tables.py` | ORM table models. They describe storage only; the domain never imports them. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class SqlAlchemyOrderRepository {
        +add(order) None
        +get(order_id) Order
        +list_all() Iterator~Order~
    }
    class UtcDateTime {
        +process_bind_param(value, dialect) datetime
        +process_result_value(value, dialect) datetime
    }
    class Base {
    }
    class OrderRecord {
    }
    class OrderLineRecord {
    }
    Base <|-- OrderLineRecord
    Base <|-- OrderRecord
    OrderLineRecord --> OrderRecord : order
    OrderReader <|.. SqlAlchemyOrderRepository
    OrderRecord --> OrderLineRecord : lines
    OrderWriter <|.. SqlAlchemyOrderRepository
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `SqlAlchemyOrderRepository`

*class* in `repository.py`

Stores orders in ``orders`` and ``order_lines``.

**Create:** `SqlAlchemyOrderRepository(sessions: sessionmaker[Session])`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `add` | method | `add(order: Order) -> None` | Insert the order and its lines in one transaction. |
| `get` | method | `get(order_id: OrderId) -> Order` | Return the order or raise ``OrderNotFoundError``. |
| `list_all` | method | `list_all() -> Iterator[Order]` | Stream orders oldest first, in batches; stops reading when the caller stops. |

### `UtcDateTime`

*class* in `tables.py` · bases: `TypeDecorator`

Store aware datetimes as UTC; return aware UTC datetimes on every database.

**Create:** `UtcDateTime()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `process_bind_param` | method | `process_bind_param(value: datetime \| None, dialect: Dialect) -> datetime \| None` | Reject naive datetimes; normalise to UTC. |
| `process_result_value` | method | `process_result_value(value: Any, dialect: Dialect) -> datetime \| None` | Attach UTC to values from databases that drop the zone. |

### `Base`

*class* in `tables.py` · bases: `DeclarativeBase`

Declarative base: shared metadata and Python-type -> column-type defaults.

**Create:** `Base()`

### `OrderRecord`

*class* in `tables.py` · bases: `Base`

One row per placed order.

**Create:** `OrderRecord()`

### `OrderLineRecord`

*class* in `tables.py` · bases: `Base`

One row per order line; ``position`` keeps the customer's order.

**Create:** `OrderLineRecord()`

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `build_engine` | `database.py` | `build_engine(url: str, *, pool_size: int = 5, echo: bool = False) -> Engine` | An engine with production pool settings (pre-ping, recycle) for server databases. |
| `build_session_factory` | `database.py` | `build_session_factory(engine: Engine) -> sessionmaker[Session]` | Sessions that keep loaded values usable after commit (no surprise lazy reloads). |
| `to_record` | `repository.py` | `to_record(order: Order) -> OrderRecord` | Domain order -> rows. |
| `to_domain` | `repository.py` | `to_domain(record: OrderRecord) -> Order` | Rows -> domain order (validated again by the domain constructors). |
<!-- pycraft:end api -->

## How it works

**Writing.** `add` maps the domain `Order` to an `OrderRecord` with its line
rows (position keeps the customer's order), then commits inside
`sessions.begin()`, which rolls back on any error.

**Reading.** `get` loads the order and its lines in two queries
(`selectinload`), then maps rows back to domain objects, which validate
themselves again. `list_all` streams with `yield_per=100`, oldest first.

```mermaid
flowchart TD
    caller(["Use case calls the OrderRepository port"]) --> kind{"Which call?"}
    kind -- add --> map_in["to_record: Order to OrderRecord + OrderLineRecord rows"]
    map_in --> tx["sessions.begin: one transaction"]
    tx --> commit{"Commit ok?"}
    commit -- yes --> stored(["Order stored"])
    commit -- "no: SQLAlchemyError" --> rollback["Rollback, raise InfrastructureError"]
    kind -- get --> select["select OrderRecord + selectinload lines"]
    select --> found{"Row found?"}
    found -- no --> missing["raise OrderNotFoundError"]
    found -- yes --> map_out["to_domain: rows to Order"]
    map_out --> order(["Order"])
    kind -- list_all --> stream["yield_per 100, ordered by placed_at, id"]
    stream --> map_out
```

```mermaid
erDiagram
    orders ||--|{ order_lines : has
    orders {
        string id PK
        string customer_id "indexed"
        datetime placed_at "UTC, indexed"
        string discount_name
        numeric subtotal "12,2 not negative"
        numeric discount "12,2 not negative"
        int version "optimistic lock"
    }
    order_lines {
        string order_id PK, FK "on delete cascade"
        int position PK
        string sku
        numeric unit_price "12,2 not negative"
        int quantity "greater than 0"
    }
```

### Scenarios

**Happy path: place an order.**

```mermaid
sequenceDiagram
    participant UseCase as PlaceOrder
    participant Repo as SqlAlchemyOrderRepository
    participant Session
    participant DB as Database
    UseCase->>Repo: add(order)
    Repo->>Repo: to_record(order)
    Repo->>Session: begin()
    Session->>DB: INSERT orders, INSERT order_lines
    DB-->>Session: ok
    Session->>DB: COMMIT
    Repo-->>UseCase: None
```

**Database fails** (duplicate id, constraint broken, server down). The
session rolls back and the use case gets an `InfrastructureError`; the API
answers 500 without leaking SQL.

```mermaid
sequenceDiagram
    participant UseCase as PlaceOrder
    participant Repo as SqlAlchemyOrderRepository
    participant DB as Database
    UseCase->>Repo: add(order)
    Repo->>DB: INSERT orders
    DB-->>Repo: IntegrityError
    Repo->>DB: ROLLBACK
    Repo-->>UseCase: raise InfrastructureError
```

**Order not found.**

```mermaid
sequenceDiagram
    participant Query as OrderQueries
    participant Repo as SqlAlchemyOrderRepository
    participant DB as Database
    Query->>Repo: get(order_id)
    Repo->>DB: SELECT orders WHERE id = ?
    DB-->>Repo: no rows
    Repo-->>Query: raise OrderNotFoundError
```

**Schema change.** Edit `tables.py`, run `make migration m="add notes"`,
read the generated script, commit both. CI runs the drift test.

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant Alembic
    participant DB as Database
    Dev->>Alembic: make migration m="add notes"
    Alembic->>DB: compare Base.metadata with schema
    Alembic-->>Dev: migrations/versions/..._add_notes.py
    Dev->>Alembic: make migrate
    Alembic->>DB: ALTER TABLE, update alembic_version
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing.domain`

**Used by:** `order_pricing`

**Third-party libraries:** `sqlalchemy`

```mermaid
flowchart LR
    order_pricing_infrastructure_sql["order_pricing.infrastructure.sql"]:::current
    order_pricing_infrastructure_sql --> order_pricing_domain["order_pricing.domain"]
    order_pricing["order_pricing"] --> order_pricing_infrastructure_sql
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

Store and read an order with SQLite, then the two error cases (tests create
tables with `create_all`; real databases use `alembic upgrade head`):

```python
import tempfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from order_pricing.domain.errors import InfrastructureError, OrderNotFoundError
from order_pricing.domain.models import CustomerId, Order, OrderId, OrderLine, PricedTotals
from order_pricing.infrastructure.sql.database import build_engine, build_session_factory
from order_pricing.infrastructure.sql.repository import SqlAlchemyOrderRepository
from order_pricing.infrastructure.sql.tables import Base

engine = build_engine(f"sqlite:///{Path(tempfile.mkdtemp()) / 'orders.db'}")
Base.metadata.create_all(engine)  # tests and demos only
repository = SqlAlchemyOrderRepository(build_session_factory(engine))

order = Order.place(
    customer_id=CustomerId("c-1"),
    lines=(OrderLine(sku="BOOK", unit_price=Decimal("12.50"), quantity=2),),
    totals=PricedTotals(subtotal=Decimal("25.00"), discount=Decimal("0.00")),
    placed_at=datetime(2026, 1, 1, tzinfo=UTC),
    discount_name="none",
)
repository.add(order)
print(repository.get(order.id).totals.subtotal)  # 25.00

# Error cases: unknown id, and a database error (duplicate primary key)
try:
    repository.get(OrderId("missing"))
except OrderNotFoundError:
    print("not found")  # not found

try:
    repository.add(order)  # same id again
except InfrastructureError as exc:
    print(type(exc.__cause__).__name__)  # IntegrityError
```

Production wiring and migrations:

```bash
export APP_DATABASE_URL="postgresql+psycopg://app@db:5432/orders"
make migrate                       # alembic upgrade head
make migration m="add order notes" # after editing tables.py; read the script
```
