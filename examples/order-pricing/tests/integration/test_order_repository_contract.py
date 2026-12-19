"""One behaviour contract, run against every ``OrderRepository`` adapter.

A new adapter (Postgres, DynamoDB, ...) joins the ``repository`` fixture's
params and must pass the same tests: Liskov substitution, checked.
"""

from collections.abc import Callable, Iterator
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine

from order_pricing.domain.errors import InfrastructureError, OrderNotFoundError
from order_pricing.domain.models import CustomerId, Order, OrderId, PricedTotals
from order_pricing.domain.ports import OrderRepository
from order_pricing.infrastructure.repositories import (
    InMemoryOrderRepository,
    JsonFileOrderRepository,
)
from order_pricing.infrastructure.sql.database import build_engine, build_session_factory
from order_pricing.infrastructure.sql.repository import SqlAlchemyOrderRepository
from order_pricing.infrastructure.sql.tables import Base
from tests.conftest import FIXED_NOW, line

pytestmark = pytest.mark.integration


@pytest.fixture
def sqlite_engine(tmp_path: Path) -> Iterator[Engine]:
    """A file-backed SQLite database with the schema (tests only: production uses Alembic)."""
    engine = build_engine(f"sqlite:///{tmp_path / 'orders.db'}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


Factory = Callable[[Path, Engine], OrderRepository]
ADAPTERS: dict[str, Factory] = {
    "memory": lambda _path, _engine: InMemoryOrderRepository(),
    "json": lambda path, _engine: JsonFileOrderRepository(path / "orders.json"),
    "sqlalchemy": lambda _path, engine: SqlAlchemyOrderRepository(build_session_factory(engine)),
}


@pytest.fixture(params=sorted(ADAPTERS))
def repository(
    request: pytest.FixtureRequest, tmp_path: Path, sqlite_engine: Engine
) -> OrderRepository:
    return ADAPTERS[request.param](tmp_path, sqlite_engine)


def make_order(customer: str = "c-1", minutes: int = 0) -> Order:
    return Order.place(
        customer_id=CustomerId(customer),
        lines=(line(sku="BOOK", price="2.50", quantity=4), line(sku="PEN", price="0.99")),
        totals=PricedTotals(subtotal=Decimal("10.99"), discount=Decimal("1.00")),
        placed_at=FIXED_NOW + timedelta(minutes=minutes),
        discount_name="fixed",
    )


def test_get_returns_the_stored_order_unchanged(repository: OrderRepository) -> None:
    order = make_order()

    repository.add(order)

    assert repository.get(order.id) == order


def test_line_order_and_money_precision_survive_storage(repository: OrderRepository) -> None:
    order = make_order()
    repository.add(order)

    stored = repository.get(order.id)

    assert [item.sku for item in stored.lines] == ["BOOK", "PEN"]
    assert stored.lines[1].unit_price == Decimal("0.99")
    assert stored.placed_at.tzinfo is not None


def test_get_unknown_order_raises_not_found(repository: OrderRepository) -> None:
    with pytest.raises(OrderNotFoundError):
        repository.get(OrderId("missing"))


def test_list_all_returns_orders_oldest_first(repository: OrderRepository) -> None:
    newer, older = make_order("c-2", minutes=5), make_order("c-1")
    repository.add(newer)
    repository.add(older)

    assert [order.id for order in repository.list_all()] == [older.id, newer.id]


def test_list_all_is_empty_for_a_new_store(repository: OrderRepository) -> None:
    assert list(repository.list_all()) == []


def test_sql_repository_wraps_database_errors(sqlite_engine: Engine) -> None:
    repository = SqlAlchemyOrderRepository(build_session_factory(sqlite_engine))
    order = make_order()
    repository.add(order)

    with pytest.raises(InfrastructureError):
        repository.add(order)  # duplicate primary key


def test_sql_repository_wraps_errors_when_tables_are_missing(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    repository = SqlAlchemyOrderRepository(build_session_factory(engine))

    try:
        with pytest.raises(InfrastructureError):
            repository.get(OrderId("x"))
        with pytest.raises(InfrastructureError):
            list(repository.list_all())
    finally:
        engine.dispose()
