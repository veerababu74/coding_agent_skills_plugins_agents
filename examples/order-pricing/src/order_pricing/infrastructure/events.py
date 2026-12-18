"""In-process event bus (Observer pattern)."""

import logging
from collections.abc import Callable

from order_pricing.domain.events import OrderPlaced

logger = logging.getLogger(__name__)

OrderPlacedHandler = Callable[[OrderPlaced], None]


class InMemoryEventBus:
    """Delivers events synchronously to subscribed handlers.

    A failing handler is logged and does not stop the others. If reactions must
    survive crashes, replace this adapter with a queue/outbox implementation.
    """

    def __init__(self) -> None:
        """Start with no subscribers."""
        self._handlers: list[OrderPlacedHandler] = []

    def subscribe(self, handler: OrderPlacedHandler) -> None:
        """Register ``handler`` for every future ``OrderPlaced`` event."""
        self._handlers.append(handler)

    def publish(self, event: OrderPlaced) -> None:
        """Call every handler with ``event``."""
        for handler in self._handlers:
            try:
                handler(event)
            # Deliberately broad: one broken subscriber must not break the others.
            except Exception:
                logger.exception("event handler failed", extra={"order_id": event.order_id})


def log_order_placed(event: OrderPlaced) -> None:
    """Example subscriber: audit log of placed orders."""
    logger.info(
        "audit: order placed",
        extra={"order_id": event.order_id, "customer_id": event.customer_id},
    )
