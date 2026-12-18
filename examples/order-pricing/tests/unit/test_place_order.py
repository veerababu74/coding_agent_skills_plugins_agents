from decimal import Decimal

import pytest

from order_pricing.application.commands import OrderLineInput, PlaceOrderCommand
from order_pricing.application.place_order import PlaceOrder
from order_pricing.domain.errors import EmptyOrderError, OrderNotFoundError, UnknownDiscountError
from order_pricing.domain.models import OrderId
from order_pricing.infrastructure.repositories import InMemoryOrderRepository
from tests.conftest import FIXED_NOW, RecordingEventPublisher


def command(**overrides: object) -> PlaceOrderCommand:
    defaults: dict[str, object] = {
        "customer_id": "c-1",
        "lines": (OrderLineInput(sku="BOOK", unit_price=Decimal("20.00"), quantity=2),),
    }
    return PlaceOrderCommand(**(defaults | overrides))  # type: ignore[arg-type]


def test_place_order_stores_order_with_discounted_total(
    place_order: PlaceOrder, orders: InMemoryOrderRepository
) -> None:
    order = place_order.execute(
        command(discount_kind="percentage", discount_params={"percent": "10"})
    )

    stored = orders.get(order.id)
    assert stored.totals.total == Decimal("36.00")
    assert stored.discount_name == "percentage"
    assert stored.placed_at == FIXED_NOW


def test_place_order_publishes_order_placed_event(
    place_order: PlaceOrder, events: RecordingEventPublisher
) -> None:
    order = place_order.execute(command())

    assert [event.order_id for event in events.published] == [order.id]
    assert events.published[0].total == Decimal("40.00")


def test_place_order_rejects_empty_order_without_side_effects(
    place_order: PlaceOrder, orders: InMemoryOrderRepository, events: RecordingEventPublisher
) -> None:
    with pytest.raises(EmptyOrderError):
        place_order.execute(command(lines=()))

    assert list(orders.list_all()) == []
    assert events.published == []


def test_place_order_rejects_unknown_discount(place_order: PlaceOrder) -> None:
    with pytest.raises(UnknownDiscountError):
        place_order.execute(command(discount_kind="mystery"))


def test_in_memory_repository_raises_for_missing_order(orders: InMemoryOrderRepository) -> None:
    with pytest.raises(OrderNotFoundError):
        orders.get(OrderId("missing"))
