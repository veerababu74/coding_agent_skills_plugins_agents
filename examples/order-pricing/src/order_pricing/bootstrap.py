"""Composition root: the single place where concrete implementations are chosen."""

import logging
from dataclasses import dataclass

from order_pricing.application.place_order import PlaceOrder
from order_pricing.config import Settings
from order_pricing.domain.ports import Clock, OrderRepository
from order_pricing.infrastructure.clock import SystemClock
from order_pricing.infrastructure.events import InMemoryEventBus, log_order_placed
from order_pricing.infrastructure.repositories import (
    InMemoryOrderRepository,
    JsonFileOrderRepository,
)


@dataclass(frozen=True, slots=True)
class Container:
    """Fully wired application objects handed to the interfaces layer."""

    settings: Settings
    clock: Clock
    orders: OrderRepository
    place_order: PlaceOrder


def configure_logging(settings: Settings) -> None:
    """Configure process-wide logging once, at startup."""
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def build_orders_repository(settings: Settings) -> OrderRepository:
    """Choose the storage adapter from configuration."""
    if settings.orders_file is None:
        return InMemoryOrderRepository()
    return JsonFileOrderRepository(settings.orders_file)


def build_container(settings: Settings | None = None) -> Container:
    """Wire the application. Tests can pass their own settings or build fakes directly."""
    resolved = settings or Settings.from_env()
    clock = SystemClock()
    orders = build_orders_repository(resolved)
    events = InMemoryEventBus()
    events.subscribe(log_order_placed)
    return Container(
        settings=resolved,
        clock=clock,
        orders=orders,
        place_order=PlaceOrder(orders=orders, events=events, clock=clock),
    )
