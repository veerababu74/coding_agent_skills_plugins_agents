"""Request/response contracts. Separate from domain models so the API can evolve safely."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field

from order_pricing.application.commands import OrderLineInput, PlaceOrderCommand
from order_pricing.application.queries import Page
from order_pricing.domain.models import Order

Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]


class _InputModel(BaseModel):
    """Base for request bodies: unknown fields are rejected, not silently dropped."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OrderLineIn(_InputModel):
    """One product line in a new order."""

    sku: str = Field(min_length=1, max_length=64, examples=["BOOK-123"])
    unit_price: Money = Field(ge=0, description="Price per unit.", examples=["12.50"])
    quantity: int = Field(gt=0, le=10_000, examples=[2])


class DiscountIn(_InputModel):
    """Discount to apply; ``kind`` must be one of the registered discount policies."""

    kind: str = Field(default="none", examples=["percentage"])
    params: dict[str, str] = Field(default_factory=dict, examples=[{"percent": "10"}])


class OrderCreate(_InputModel):
    """Body of ``POST /v1/orders``."""

    customer_id: str = Field(min_length=1, max_length=64, examples=["c-42"])
    lines: list[OrderLineIn] = Field(min_length=1, max_length=100)
    discount: DiscountIn = Field(default_factory=DiscountIn)

    def to_command(self) -> PlaceOrderCommand:
        """Translate the HTTP payload into the application's command."""
        return PlaceOrderCommand(
            customer_id=self.customer_id,
            lines=tuple(
                OrderLineInput(sku=line.sku, unit_price=line.unit_price, quantity=line.quantity)
                for line in self.lines
            ),
            discount_kind=self.discount.kind,
            discount_params=self.discount.params,
        )


class OrderLineOut(BaseModel):
    """A priced order line."""

    sku: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal


class OrderOut(BaseModel):
    """Public representation of an order. Money is serialised as decimal strings."""

    id: str
    customer_id: str
    placed_at: datetime
    lines: list[OrderLineOut]
    discount_name: str
    subtotal: Decimal
    discount: Decimal
    total: Decimal

    @classmethod
    def from_domain(cls, order: Order) -> Self:
        """Map a domain order to its API representation."""
        return cls(
            id=order.id,
            customer_id=order.customer_id,
            placed_at=order.placed_at,
            lines=[
                OrderLineOut(
                    sku=line.sku,
                    unit_price=line.unit_price,
                    quantity=line.quantity,
                    subtotal=line.subtotal,
                )
                for line in order.lines
            ],
            discount_name=order.discount_name,
            subtotal=order.totals.subtotal,
            discount=order.totals.discount,
            total=order.totals.total,
        )


class OrderPage(BaseModel):
    """A page of orders; follow ``next_offset`` until it is ``null``."""

    items: list[OrderOut]
    limit: int
    offset: int
    next_offset: int | None

    @classmethod
    def from_page(cls, page: Page) -> Self:
        """Map an application page to its API representation."""
        return cls(
            items=[OrderOut.from_domain(order) for order in page.items],
            limit=page.limit,
            offset=page.offset,
            next_offset=page.next_offset,
        )


class FieldError(BaseModel):
    """One failed validation rule."""

    field: str
    message: str


class Problem(BaseModel):
    """RFC 9457 problem details, returned for every error response."""

    type: str = Field(examples=["https://errors.order-pricing.example/order-not-found"])
    title: str = Field(examples=["Order not found"])
    status: int = Field(examples=[404])
    detail: str | None = None
    instance: str | None = None
    request_id: str | None = None
    errors: list[FieldError] | None = None
