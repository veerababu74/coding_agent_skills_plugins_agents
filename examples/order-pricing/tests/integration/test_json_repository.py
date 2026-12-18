from decimal import Decimal
from pathlib import Path

import pytest

from order_pricing.domain.errors import InfrastructureError, OrderNotFoundError
from order_pricing.domain.models import CustomerId, Order, OrderId, PricedTotals
from order_pricing.infrastructure.repositories import JsonFileOrderRepository
from tests.conftest import FIXED_NOW, line

pytestmark = pytest.mark.integration


def make_order() -> Order:
    return Order.place(
        customer_id=CustomerId("c-1"),
        lines=(line(price="2.50", quantity=4),),
        totals=PricedTotals(subtotal=Decimal("10.00"), discount=Decimal("1.00")),
        placed_at=FIXED_NOW,
        discount_name="fixed",
    )


def test_json_repository_round_trips_orders(tmp_path: Path) -> None:
    repository = JsonFileOrderRepository(tmp_path / "nested" / "orders.json")
    order = make_order()

    repository.add(order)

    assert repository.get(order.id) == order
    assert list(JsonFileOrderRepository(tmp_path / "nested" / "orders.json").list_all()) == [order]


def test_json_repository_raises_for_missing_order(tmp_path: Path) -> None:
    with pytest.raises(OrderNotFoundError):
        JsonFileOrderRepository(tmp_path / "orders.json").get(OrderId("nope"))


def test_json_repository_wraps_corrupt_file_error(tmp_path: Path) -> None:
    path = tmp_path / "orders.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(InfrastructureError):
        list(JsonFileOrderRepository(path).list_all())
