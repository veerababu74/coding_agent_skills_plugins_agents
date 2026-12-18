from decimal import Decimal

import pytest

from order_pricing.domain.events import OrderPlaced
from order_pricing.domain.models import CustomerId, OrderId
from order_pricing.infrastructure.events import InMemoryEventBus, log_order_placed

EVENT = OrderPlaced(order_id=OrderId("o-1"), customer_id=CustomerId("c-1"), total=Decimal(1))


def test_event_bus_delivers_to_all_subscribers() -> None:
    bus = InMemoryEventBus()
    received: list[OrderPlaced] = []
    bus.subscribe(received.append)
    bus.subscribe(received.append)

    bus.publish(EVENT)

    assert received == [EVENT, EVENT]


def test_event_bus_isolates_failing_subscriber(caplog: pytest.LogCaptureFixture) -> None:
    bus = InMemoryEventBus()
    received: list[OrderPlaced] = []

    def failing(_: OrderPlaced) -> None:
        raise RuntimeError

    bus.subscribe(failing)
    bus.subscribe(received.append)

    bus.publish(EVENT)

    assert received == [EVENT]
    assert "event handler failed" in caplog.text


def test_log_order_placed_writes_audit_line(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")

    log_order_placed(EVENT)

    assert "audit: order placed" in caplog.text
