# SQLAlchemy 2.x Recipes

Checked against SQLAlchemy 2.1, Alembic 1.20 and testcontainers 4.15. Each
recipe is a starting point: keep the shape, rename to your domain.

## Unit of Work: several repositories, one transaction

Use it when one use case must write several aggregates atomically (place an
order and reserve stock). The use case depends on the `UnitOfWork` port; the
SQL version shares one session between the repositories.

```python
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker


class UnitOfWork(Protocol):  # domain/ports.py
    orders: OrderRepository
    stock: StockRepository

    def commit(self) -> None: ...


class SqlUnitOfWork:  # infrastructure/sql/unit_of_work.py
    def __init__(self, session: Session) -> None:
        self.orders = SqlOrderRepository(session)
        self.stock = SqlStockRepository(session)
        self._session = session

    def commit(self) -> None:
        self._session.commit()


@contextmanager
def unit_of_work(sessions: sessionmaker[Session]) -> Iterator[SqlUnitOfWork]:
    """One transaction; rolled back unless the use case calls commit()."""
    with sessions() as session:
        try:
            yield SqlUnitOfWork(session)
        finally:
            session.rollback()  # no-op after commit
```

```python
# application
with self._uow_factory() as uow:
    order = Order.place(...)
    uow.stock.reserve(order.lines)
    uow.orders.add(order)
    uow.commit()
```

Repositories used inside a unit of work take a `Session`, not a
`sessionmaker`, and never commit.

## Session per request (FastAPI)

```python
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Iterator[Session]:
    sessions = request.app.state.container.sessions  # built once at startup
    with sessions.begin() as session:  # commit on success, rollback on error
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
```

Prefer injecting a use case built from the container over passing sessions
into route functions; the route should not know about SQL either.

## Async engine and session

```python
from sqlalchemy.ext.asyncio import AsyncAttrs, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(AsyncAttrs, DeclarativeBase):
    pass


engine = create_async_engine("postgresql+asyncpg://app@db/orders", pool_size=5, pool_pre_ping=True)
sessions = async_sessionmaker(engine, expire_on_commit=False)


async def get_order(order_id: str) -> Order:
    async with sessions() as session:
        query = select(OrderRecord).options(selectinload(OrderRecord.lines))
        record = (await session.scalars(query.where(OrderRecord.id == order_id))).one_or_none()
    if record is None:
        raise OrderNotFoundError(order_id)
    return to_domain(record)
```

Install `sqlalchemy[asyncio]` plus the driver (`asyncpg`, `aiosqlite`).
Dispose the engine on shutdown: `await engine.dispose()`. Create tables in
async tests with `await conn.run_sync(Base.metadata.create_all)`.

## Keyset pagination

```python
def page_after(session: Session, after_id: int | None, size: int = 50) -> Sequence[Order]:
    query = select(OrderRecord).order_by(OrderRecord.id).limit(size)
    if after_id is not None:
        query = query.where(OrderRecord.id > after_id)
    return [to_domain(r) for r in session.scalars(query)]
```

Return the last id as the cursor. `OFFSET` scans every skipped row and
shifts when rows are inserted; keyset does neither. For a non-unique sort
column, sort and compare on `(placed_at, id)`.

## Upsert (PostgreSQL)

```python
from sqlalchemy.dialects.postgresql import insert

statement = insert(PriceRecord).values(rows)
statement = statement.on_conflict_do_update(
    index_elements=[PriceRecord.sku],
    set_={"amount": statement.excluded.amount, "updated_at": func.now()},
)
session.execute(statement)
```

SQLite has the same API in `sqlalchemy.dialects.sqlite`.

## Large collections: write-only relationships

```python
class Customer(Base):
    orders: WriteOnlyMapped["OrderRecord"] = relationship(passive_deletes=True)


# count or page without loading the collection
total = session.scalar(select(func.count()).select_from(customer.orders.select().subquery()))
recent = session.scalars(customer.orders.select().order_by(OrderRecord.id.desc()).limit(10))
```

## Optimistic locking

```python
class OrderRecord(Base):
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
```

A concurrent update raises `StaleDataError`; translate it into a domain
`ConcurrencyError` and let the caller retry or report a conflict (HTTP 409).

## Alembic `env.py` essentials

```python
def render_item(kind: str, item: Any, context: AutogenContext) -> str | Literal[False]:
    """Custom column types are written as their plain SQLAlchemy type."""
    if kind == "type" and isinstance(item, TypeDecorator):
        return f"sa.{item.impl!r}"
    return False


context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    compare_type=True,
    render_as_batch=connection.dialect.name == "sqlite",
    render_item=render_item,
)
```

`alembic.ini`: `prepend_sys_path = src`, `path_separator = os`, and a
sortable `file_template` such as `%%(year)d%%(month).2d%%(day).2d_%%(rev)s_%%(slug)s`.
Never put a database URL with a password in `alembic.ini`.

## Migration tests

```python
@pytest.fixture
def alembic_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    monkeypatch.setenv("APP_DATABASE_URL", f"sqlite:///{tmp_path / 'migrated.db'}")
    return Config(PROJECT_ROOT / "alembic.ini")


def test_models_and_migrations_have_no_drift(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)  # raises AutogenerateDiffsDetected on drift


def test_downgrade_to_base(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
```

## PostgreSQL in tests (testcontainers)

```python
from testcontainers.community.postgres import PostgresContainer


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer("postgres:18-alpine", driver="psycopg") as container:
        yield container.get_connection_url()
```

Mark these tests (`@pytest.mark.postgres`) and run them in CI where Docker is
available; keep the fast SQLite suite for every commit.

## Zero-downtime column change (expand/contract)

Renaming `orders.note` to `orders.customer_note` on a live table:

1. Migration: add `customer_note` (nullable). Release.
2. Code writes both columns, reads `note`. Release.
3. Data migration: copy `note` to `customer_note` in batches. Release.
4. Code reads and writes `customer_note` only. Release.
5. Migration: drop `note`. Add NOT NULL to `customer_note` if needed. Release.

Each step is safe to roll back on its own.
