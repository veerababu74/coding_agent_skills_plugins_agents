"""Core entities and value objects for orders."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import NewType, Self
from uuid import uuid4

from order_pricing.domain.errors import EmptyOrderError, InvalidOrderLineError

OrderId = NewType("OrderId", str)
CustomerId = NewType("CustomerId", str)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def to_money(amount: Decimal) -> Decimal:
    """Round an amount to cents using commercial rounding."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class OrderLine:
    """One product line in an order. Immutable and always valid."""

    sku: str
    unit_price: Decimal
    quantity: int

    def __post_init__(self) -> None:
        """Enforce invariants at construction so invalid lines cannot exist."""
        if not self.sku.strip():
            raise InvalidOrderLineError("SKU must not be blank")
        if self.unit_price < 0:
            raise InvalidOrderLineError(f"Unit price must be >= 0, got {self.unit_price}")
        if self.quantity <= 0:
            raise InvalidOrderLineError(f"Quantity must be > 0, got {self.quantity}")

    @property
    def subtotal(self) -> Decimal:
        """Price of this line before discounts."""
        return to_money(self.unit_price * self.quantity)


@dataclass(frozen=True, slots=True)
class PricedTotals:
    """Result of pricing an order."""

    subtotal: Decimal
    discount: Decimal

    @property
    def total(self) -> Decimal:
        """Amount the customer pays; never negative."""
        return max(to_money(self.subtotal - self.discount), ZERO)


@dataclass(frozen=True, slots=True)
class Order:
    """A placed order with its priced totals."""

    id: OrderId
    customer_id: CustomerId
    lines: tuple[OrderLine, ...]
    totals: PricedTotals
    placed_at: datetime
    discount_name: str = field(default="none")

    @classmethod
    def new_id(cls) -> OrderId:
        """Generate a unique order id."""
        return OrderId(uuid4().hex)

    @classmethod
    def place(
        cls,
        *,
        customer_id: CustomerId,
        lines: tuple[OrderLine, ...],
        totals: PricedTotals,
        placed_at: datetime,
        discount_name: str,
    ) -> Self:
        """Create a new order, enforcing that it is not empty."""
        if not lines:
            raise EmptyOrderError
        return cls(
            id=cls.new_id(),
            customer_id=customer_id,
            lines=lines,
            totals=totals,
            placed_at=placed_at,
            discount_name=discount_name,
        )

    @property
    def total_quantity(self) -> int:
        """Number of items across all lines."""
        return sum(line.quantity for line in self.lines)


def subtotal_of(lines: tuple[OrderLine, ...]) -> Decimal:
    """Sum of line subtotals."""
    return to_money(sum((line.subtotal for line in lines), start=ZERO))
