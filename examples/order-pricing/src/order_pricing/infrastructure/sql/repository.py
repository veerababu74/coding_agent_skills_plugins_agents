"""``OrderRepository`` on a relational database (Repository pattern).

Each call is one short transaction. Mapping between rows and domain objects
stays in this module, so the domain doesn't know it is stored in SQL. When a
use case writes several aggregates atomically, pass a Unit of Work instead
(python-sqlalchemy skill).
"""

from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from order_pricing.domain.errors import InfrastructureError, OrderNotFoundError
from order_pricing.domain.models import CustomerId, Order, OrderId, OrderLine, PricedTotals
from order_pricing.infrastructure.sql.tables import OrderLineRecord, OrderRecord

STREAM_BATCH = 100


class SqlAlchemyOrderRepository:
    """Stores orders in ``orders`` and ``order_lines``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        """Use ``sessions`` (built once in bootstrap) for every call."""
        self._sessions = sessions

    def add(self, order: Order) -> None:
        """Insert the order and its lines in one transaction."""
        try:
            with self._sessions.begin() as session:
                session.add(to_record(order))
        except SQLAlchemyError as exc:
            raise InfrastructureError(f"Cannot store order {order.id}") from exc

    def get(self, order_id: OrderId) -> Order:
        """Return the order or raise ``OrderNotFoundError``."""
        query = select(OrderRecord).options(selectinload(OrderRecord.lines))
        try:
            with self._sessions() as session:
                record = session.scalars(query.where(OrderRecord.id == order_id)).one_or_none()
        except SQLAlchemyError as exc:
            raise InfrastructureError(f"Cannot read order {order_id}") from exc
        if record is None:
            raise OrderNotFoundError(order_id)
        return to_domain(record)

    def list_all(self) -> Iterator[Order]:
        """Stream orders oldest first, in batches; stops reading when the caller stops."""
        query = (
            select(OrderRecord)
            .options(selectinload(OrderRecord.lines))
            .order_by(OrderRecord.placed_at, OrderRecord.id)
            .execution_options(yield_per=STREAM_BATCH)
        )
        try:
            with self._sessions() as session:
                for record in session.scalars(query):
                    yield to_domain(record)
        except SQLAlchemyError as exc:
            raise InfrastructureError("Cannot list orders") from exc


def to_record(order: Order) -> OrderRecord:
    """Domain order -> rows."""
    return OrderRecord(
        id=order.id,
        customer_id=order.customer_id,
        placed_at=order.placed_at,
        discount_name=order.discount_name,
        subtotal=order.totals.subtotal,
        discount=order.totals.discount,
        lines=[
            OrderLineRecord(
                position=position, sku=line.sku, unit_price=line.unit_price, quantity=line.quantity
            )
            for position, line in enumerate(order.lines)
        ],
    )


def to_domain(record: OrderRecord) -> Order:
    """Rows -> domain order (validated again by the domain constructors)."""
    return Order(
        id=OrderId(record.id),
        customer_id=CustomerId(record.customer_id),
        placed_at=record.placed_at,
        discount_name=record.discount_name,
        totals=PricedTotals(subtotal=record.subtotal, discount=record.discount),
        lines=tuple(
            OrderLine(sku=line.sku, unit_price=line.unit_price, quantity=line.quantity)
            for line in record.lines
        ),
    )
