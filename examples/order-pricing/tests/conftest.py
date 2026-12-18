from datetime import UTC, datetime
from decimal import Decimal

import pytest

from order_pricing.application.place_order import PlaceOrder
from order_pricing.domain.events import OrderPlaced
from order_pricing.domain.models import OrderLine
from order_pricing.infrastructure.repositories import InMemoryOrderRepository

FIXED_NOW = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)


class FixedClock:
    """Deterministic clock for tests."""

    def __init__(self, now: datetime = FIXED_NOW) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


class RecordingEventPublisher:
    """Fake publisher that remembers what was published."""

    def __init__(self) -> None:
        self.published: list[OrderPlaced] = []

    def publish(self, event: OrderPlaced) -> None:
        self.published.append(event)


def line(sku: str = "BOOK", price: str = "10.00", quantity: int = 1) -> OrderLine:
    return OrderLine(sku=sku, unit_price=Decimal(price), quantity=quantity)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def orders() -> InMemoryOrderRepository:
    return InMemoryOrderRepository()


@pytest.fixture
def events() -> RecordingEventPublisher:
    return RecordingEventPublisher()


@pytest.fixture
def place_order(
    orders: InMemoryOrderRepository, events: RecordingEventPublisher, clock: FixedClock
) -> PlaceOrder:
    return PlaceOrder(orders=orders, events=events, clock=clock)
