from decimal import Decimal

import pytest

from order_pricing.domain.errors import EmptyOrderError, InvalidOrderLineError
from order_pricing.domain.models import CustomerId, Order, OrderLine, PricedTotals
from tests.conftest import FIXED_NOW, line


@pytest.mark.parametrize(
    ("sku", "price", "quantity"),
    [(" ", "1.00", 1), ("A", "-0.01", 1), ("A", "1.00", 0)],
)
def test_order_line_rejects_invalid_data(sku: str, price: str, quantity: int) -> None:
    with pytest.raises(InvalidOrderLineError):
        OrderLine(sku=sku, unit_price=Decimal(price), quantity=quantity)


def test_order_line_subtotal_rounds_half_up_to_cents() -> None:
    assert line(price="0.125", quantity=1).subtotal == Decimal("0.13")


def test_priced_totals_never_negative() -> None:
    totals = PricedTotals(subtotal=Decimal("5.00"), discount=Decimal("9.00"))

    assert totals.total == Decimal("0.00")


def test_order_place_rejects_empty_lines() -> None:
    with pytest.raises(EmptyOrderError):
        Order.place(
            customer_id=CustomerId("c-1"),
            lines=(),
            totals=PricedTotals(Decimal(0), Decimal(0)),
            placed_at=FIXED_NOW,
            discount_name="none",
        )


def test_order_total_quantity_sums_lines() -> None:
    order = Order.place(
        customer_id=CustomerId("c-1"),
        lines=(line(quantity=2), line(sku="PEN", quantity=3)),
        totals=PricedTotals(Decimal(0), Decimal(0)),
        placed_at=FIXED_NOW,
        discount_name="none",
    )

    assert order.total_quantity == 5
