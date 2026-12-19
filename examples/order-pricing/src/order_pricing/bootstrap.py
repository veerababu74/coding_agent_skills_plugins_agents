"""Composition root: the single place where concrete implementations are chosen."""

from dataclasses import dataclass

from order_pricing.application.place_order import PlaceOrder
from order_pricing.application.queries import OrderQueries
from order_pricing.config import Settings
from order_pricing.domain.ports import Clock, OrderRepository
from order_pricing.infrastructure.clock import SystemClock
from order_pricing.infrastructure.events import InMemoryEventBus, log_order_placed
from order_pricing.infrastructure.repositories import (
    InMemoryOrderRepository,
    JsonFileOrderRepository,
)
from order_pricing.infrastructure.sql.database import build_engine, build_session_factory
from order_pricing.infrastructure.sql.repository import SqlAlchemyOrderRepository
from order_pricing.logging_config import configure_logging as _configure_logging

# Third-party loggers that are too chatty at INFO for production.
QUIET_LOGGERS = {"uvicorn.access": "WARNING", "httpx": "WARNING"}


@dataclass(frozen=True, slots=True)
class Container:
    """Fully wired application objects handed to the interfaces layer."""

    settings: Settings
    clock: Clock
    orders: OrderRepository
    place_order: PlaceOrder
    order_queries: OrderQueries


def configure_logging(settings: Settings) -> None:
    """Configure process-wide logging once, at startup."""
    _configure_logging(
        level=settings.log_level,
        json_output=settings.log_json,
        service=settings.service_name,
        quiet_loggers=QUIET_LOGGERS,
    )


def build_orders_repository(settings: Settings) -> OrderRepository:
    """Choose the storage adapter from configuration: SQL, JSON file or memory."""
    if settings.database_url is not None:
        engine = build_engine(settings.database_url)
        return SqlAlchemyOrderRepository(build_session_factory(engine))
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
        order_queries=OrderQueries(orders),
    )
