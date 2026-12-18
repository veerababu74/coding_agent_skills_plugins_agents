"""Input DTOs for use cases (Command pattern): validated, immutable requests."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class OrderLineInput:
    """One requested line, as received from an interface."""

    sku: str
    unit_price: Decimal
    quantity: int


@dataclass(frozen=True, slots=True)
class PlaceOrderCommand:
    """Request to price and place an order."""

    customer_id: str
    lines: tuple[OrderLineInput, ...]
    discount_kind: str = "none"
    discount_params: Mapping[str, str] = field(default_factory=dict)
