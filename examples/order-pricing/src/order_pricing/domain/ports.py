"""Abstractions the domain and application layers depend on.

Infrastructure provides the implementations; ``bootstrap.py`` wires them.
Each Protocol is small and role-based (Interface Segregation).
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Protocol

from order_pricing.domain.events import OrderPlaced
from order_pricing.domain.models import Order, OrderId


class Clock(Protocol):
    """Source of the current time, injectable for deterministic tests."""

    def now(self) -> datetime:
        """Return the current timezone-aware time."""
        ...


class OrderReader(Protocol):
    """Read access to stored orders."""

    def get(self, order_id: OrderId) -> Order:
        """Return the order or raise ``OrderNotFoundError``."""
        ...

    def list_all(self) -> Iterator[Order]:
        """Iterate over all orders, oldest first (by ``placed_at``, then ``id``)."""
        ...


class OrderWriter(Protocol):
    """Write access to stored orders."""

    def add(self, order: Order) -> None:
        """Persist a new order."""
        ...


class OrderRepository(OrderReader, OrderWriter, Protocol):
    """Full repository: read and write."""


class EventPublisher(Protocol):
    """Publishes domain events to interested subscribers."""

    def publish(self, event: OrderPlaced) -> None:
        """Deliver the event to every subscriber."""
        ...
