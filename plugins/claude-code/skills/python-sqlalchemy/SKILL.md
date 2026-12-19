---
name: python-sqlalchemy
description: Design SQLAlchemy 2.x data layers in Python - typed ORM models (Mapped, mapped_column, DeclarativeBase, type_annotation_map), naming conventions, money as Numeric and timezone-aware datetimes, constraints and indexes, relationships without N+1 (lazy="raise", selectinload), engine and session lifecycle, Repository and Unit of Work over domain models, async (AsyncSession, asyncpg), Alembic migrations (autogenerate, drift check, zero-downtime expand/contract), and testing (repository contract tests, migration tests). Use when creating or reviewing database models, queries, sessions, repositories or migrations, or fixing PCF1xx findings.
---

# SQLAlchemy 2.x Data Layers

Goal: a data layer a new developer can read in one sitting, that changes by
migration, never by surprise, and that the domain does not know exists.

Reference: `examples/order-pricing/src/order_pricing/infrastructure/sql/` and
`examples/order-pricing/migrations/`. Recipes (Unit of Work, async, keyset
pagination, upsert, testcontainers, expand/contract):
`references/sqlalchemy-recipes.md`.

## Layout

```text
infrastructure/sql/
  tables.py      # ORM models: storage shape only, never imported by the domain
  database.py    # build_engine(), build_session_factory(): once per process
  repository.py  # implements the domain port; maps rows <-> domain objects
migrations/      # Alembic: env.py, script.py.mako, versions/
```

`bootstrap` builds the engine from settings (`APP_DATABASE_URL`) and injects
the session factory into the repository. Nothing else creates engines.

## Models

```python
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, MetaData, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {Decimal: Numeric(12, 2), datetime: UtcDateTime}  # noqa: RUF012


class OrderRecord(Base):
    __tablename__ = "orders"
    __table_args__ = (CheckConstraint("subtotal >= 0", name="subtotal_not_negative"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(64), index=True)
    placed_at: Mapped[datetime] = mapped_column(index=True)
    subtotal: Mapped[Decimal]
    note: Mapped[str | None] = mapped_column(String(500))  # Optional -> NULL allowed
    version: Mapped[int] = mapped_column(default=1)
    lines: Mapped[list["OrderLineRecord"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="raise"
    )

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012 - optimistic locking
```

Rules:

1. **Typed 2.x style only**: `Mapped[...]` plus `mapped_column()`,
   `class Base(DeclarativeBase)`. `Mapped[str | None]` means nullable; plain
   `Mapped[str]` means NOT NULL. No bare `Column()` attributes (PCF101), no
   `declarative_base()` (PCF103).
2. **Name every constraint** with a `MetaData(naming_convention=...)`, or
   Alembic cannot drop or rename them later.
3. **Money is `Numeric(p, s)` with `Decimal`**, never `Float` (PCF105).
4. **Times are timezone-aware**: `DateTime(timezone=True)` or a `TypeDecorator`
   that rejects naive values (PCF106). Store UTC.
5. **Constraints live in the database too**: `CheckConstraint`, `UniqueConstraint`,
   `ForeignKey(ondelete=...)`, NOT NULL. The domain validates for users; the
   database protects the data from every other writer.
6. **Index what you filter and sort on**, and every foreign key column.
7. **Bounded strings** (`String(64)`): a length is documentation and protection.
8. **Table models are not domain models.** Map in the repository (`to_record`,
   `to_domain`) so storage can change (split a table, add a version column)
   without touching business code. For CRUD-only services a single model is fine;
   decide once and write it down.

## Relationships and loading

- Default every relationship to `lazy="raise"`: a missing eager load fails
  in tests instead of firing one query per row in production (N+1).
- Load what the use case needs, explicitly: `selectinload()` for collections,
  `joinedload()` for many-to-one.
- Large collections: `WriteOnlyMapped[...]` and query them, never load them
  whole. `lazy="dynamic"` is legacy (PCF107).
- `cascade="all, delete-orphan"` only for true parts of an aggregate (order
  lines), with `ondelete="CASCADE"` on the foreign key and `passive_deletes=True`.

## Engine and sessions

```python
def build_engine(url: str, *, pool_size: int = 5) -> Engine:
    return create_engine(
        url, pool_size=pool_size, max_overflow=pool_size, pool_pre_ping=True, pool_recycle=1800
    )


sessions = sessionmaker(engine, expire_on_commit=False)
```

- **One engine per process** (it owns the pool), built in the composition root.
  Call `engine.dispose()` on shutdown, and after `fork()` in worker processes.
- **One session per unit of work** (request, message, job): never a global
  session, never shared across threads or tasks.
- `with sessions.begin() as session:` commits on success and rolls back on any
  exception. No manual `commit()` scattered through code.
- `expire_on_commit=False` so returned objects stay usable after commit.
- Pool: `pool_pre_ping` survives database restarts; size the pool from the
  database's connection limit divided by the number of processes.
- SQLite: turn on `PRAGMA foreign_keys=ON` with a `connect` event listener.

## Queries

- 2.x API: `session.scalars(select(Order).where(...))`, `session.execute(...)`,
  `session.get(Order, id)`. No `session.query()` (PCF102).
- `one()` / `one_or_none()` / `first()` say what you expect; a repository turns
  "no row" into the domain's `NotFoundError`.
- Parameters always bound (`where(Order.id == order_id)`, `text(":id")`): never
  f-strings in SQL (PCS106).
- Page with keyset pagination (`WHERE id > :last ORDER BY id LIMIT n`) for big
  tables; stream with `execution_options(yield_per=100)`.
- Bulk writes: `session.execute(insert(Order), rows)`; upsert with the
  dialect's `insert().on_conflict_do_update()`.

## Repository and Unit of Work

The repository implements a domain port and hides SQLAlchemy:

```python
class SqlAlchemyOrderRepository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def get(self, order_id: OrderId) -> Order:
        query = select(OrderRecord).options(selectinload(OrderRecord.lines))
        try:
            with self._sessions() as session:
                record = session.scalars(query.where(OrderRecord.id == order_id)).one_or_none()
        except SQLAlchemyError as exc:
            raise InfrastructureError(f"Cannot read order {order_id}") from exc
        if record is None:
            raise OrderNotFoundError(order_id)
        return to_domain(record)
```

When one use case writes several aggregates atomically, inject a Unit of Work
that opens one transaction and hands the same session to every repository
(`references/sqlalchemy-recipes.md`). Translate `SQLAlchemyError` into the
domain's infrastructure error at the adapter edge, with the cause chained.

## Async

Use `create_async_engine("postgresql+asyncpg://...")`,
`async_sessionmaker(engine, expire_on_commit=False)` and install
`sqlalchemy[asyncio]` (greenlet is no longer a default dependency in 2.1).
Lazy loading cannot run implicitly under asyncio: load eagerly, or use
`AsyncAttrs` and `await obj.awaitable_attrs.lines`. One `AsyncSession` per task.

## Migrations (Alembic)

- The schema is owned by Alembic. `Base.metadata.create_all()` belongs in tests
  and throwaway scripts only (PCF104).
- `alembic revision --autogenerate -m "add order notes"`, then **read the
  script**: autogenerate misses renames (it sees drop + add), server defaults and
  some type changes.
- `env.py`: URL from the environment, `target_metadata = Base.metadata`,
  `compare_type=True`, `render_as_batch=True` for SQLite, and a `render_item`
  hook so custom types render as plain SQLAlchemy types (migrations must not
  import application code).
- One concern per migration; `downgrade()` written and tested; never edit a
  migration that ran anywhere shared: add a new one.
- **Zero-downtime (expand/contract)**: add nullable column, deploy code that
  writes both, backfill in batches, deploy code that reads the new column, then
  add NOT NULL or drop the old column in a later release.
- Data migrations: separate revisions, batched, idempotent; no ORM models inside
  migrations (use `sa.table()` / `op.execute`).
- Run migrations as a release step (`alembic upgrade head`), not on app start
  when several replicas boot at once.

## Testing

- **One contract test suite** parametrised over every repository adapter
  (in-memory, SQL...): same behaviour, Liskov checked
  (`tests/integration/test_order_repository_contract.py`).
- **Migration tests**: `upgrade head` on an empty database, `alembic check`
  (models and migrations agree), `downgrade base`.
- SQLite file databases for speed; the real engine (PostgreSQL through
  testcontainers) for dialect features: `JSONB`, `ON CONFLICT`, locking.
- Each test gets a fresh database or a transaction rolled back at the end.

## Checklist

- [ ] `Mapped[...]` + `mapped_column()`, `DeclarativeBase`, naming convention.
- [ ] Money `Numeric` + `Decimal`; datetimes timezone-aware UTC.
- [ ] Constraints, foreign keys with `ondelete`, indexes on filters and FKs.
- [ ] Relationships `lazy="raise"`; eager loading chosen per query.
- [ ] One engine per process; one session per unit of work; `sessions.begin()`.
- [ ] `select()` API; bound parameters; keyset pagination for large tables.
- [ ] Repository maps rows to domain objects and wraps `SQLAlchemyError`.
- [ ] Alembic owns the schema; drift test in CI; expand/contract for live tables.
- [ ] Contract tests over every adapter; migration up/down tests.

## Finding codes (framework_check)

| Code | Problem | Fix |
|---|---|---|
| PCF101 | `Column()` attribute in a model class | `name: Mapped[T] = mapped_column(...)` |
| PCF102 | `session.query(...)` (legacy Query API) | `session.scalars(select(Model).where(...))` |
| PCF103 | `declarative_base()` | `class Base(DeclarativeBase): ...` |
| PCF104 | `metadata.create_all()` in application code | Alembic migration; `create_all` only in tests |
| PCF105 | `Float` for a money column | `Numeric(12, 2)` with `Decimal` |
| PCF106 | `DateTime` without `timezone=True` | `DateTime(timezone=True)` or an aware `TypeDecorator` |
| PCF107 | `relationship(lazy="dynamic")` | `WriteOnlyMapped[...]` or an explicit query |
