"""ORM table models. They describe storage only; the domain never imports them.

Design rules shown here:

* SQLAlchemy 2.x typed declarative style: ``Mapped[...]`` + ``mapped_column``.
* A naming convention for constraints, so Alembic migrations get stable names.
* Money as ``Numeric(12, 2)`` (never float) and timestamps as timezone-aware UTC.
* Database constraints repeat the domain's invariants (defence in depth).
* Relationships default to ``lazy="raise"``: queries say what they load, so an
  accidental N+1 query fails loudly in tests instead of slowly in production.
* ``version_id_col`` gives optimistic locking for concurrent updates.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, MetaData, Numeric, String
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
MONEY = Numeric(12, 2)
SKU_LENGTH = 64


class UtcDateTime(TypeDecorator[datetime]):
    """Store aware datetimes as UTC; return aware UTC datetimes on every database.

    SQLite has no timezone support and returns naive values; without this the
    same code would behave differently in tests (SQLite) and production (Postgres).
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:  # noqa: ARG002
        """Reject naive datetimes; normalise to UTC."""
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime: pass a timezone-aware value")
        return value.astimezone(UTC)

    def process_result_value(self, value: Any, dialect: Dialect) -> datetime | None:  # noqa: ANN401, ARG002
        """Attach UTC to values from databases that drop the zone."""
        if not isinstance(value, datetime):
            return None
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    """Declarative base: shared metadata and Python-type -> column-type defaults."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {Decimal: MONEY, datetime: UtcDateTime}  # noqa: RUF012


class OrderRecord(Base):
    """One row per placed order."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="subtotal_not_negative"),
        CheckConstraint("discount >= 0", name="discount_not_negative"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(64), index=True)
    placed_at: Mapped[datetime] = mapped_column(index=True)
    discount_name: Mapped[str] = mapped_column(String(32))
    subtotal: Mapped[Decimal]
    discount: Mapped[Decimal]
    version: Mapped[int] = mapped_column(default=1)
    lines: Mapped[list["OrderLineRecord"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderLineRecord.position",
        lazy="raise",
    )

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class OrderLineRecord(Base):
    """One row per order line; ``position`` keeps the customer's order."""

    __tablename__ = "order_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(SKU_LENGTH))
    unit_price: Mapped[Decimal]
    quantity: Mapped[int]
    order: Mapped[OrderRecord] = relationship(back_populates="lines", lazy="raise")
