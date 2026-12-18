"""Use case: price and place an order."""

import logging

from order_pricing.application.commands import PlaceOrderCommand
from order_pricing.domain.discounts import DiscountPolicy, create_discount_policy
from order_pricing.domain.events import OrderPlaced
from order_pricing.domain.models import (
    CustomerId,
    Order,
    OrderLine,
    PricedTotals,
    subtotal_of,
)
from order_pricing.domain.ports import Clock, EventPublisher, OrderWriter

logger = logging.getLogger(__name__)


class PlaceOrder:
    """Orchestrates pricing, persistence and notification. Holds no business rules itself."""

    def __init__(self, orders: OrderWriter, events: EventPublisher, clock: Clock) -> None:
        """Receive collaborators as abstractions (Dependency Inversion)."""
        self._orders = orders
        self._events = events
        self._clock = clock

    def execute(self, command: PlaceOrderCommand) -> Order:
        """Price, store and announce the order described by ``command``.

        Raises:
            EmptyOrderError: the command has no lines.
            InvalidOrderLineError: a line has invalid data.
            UnknownDiscountError, InvalidDiscountError: the discount is not valid.
        """
        lines = tuple(
            OrderLine(sku=line.sku, unit_price=line.unit_price, quantity=line.quantity)
            for line in command.lines
        )
        policy = create_discount_policy(command.discount_kind, command.discount_params)
        order = Order.place(
            customer_id=CustomerId(command.customer_id),
            lines=lines,
            totals=self._price(lines, policy),
            placed_at=self._clock.now(),
            discount_name=policy.name,
        )
        self._orders.add(order)
        self._events.publish(
            OrderPlaced(order_id=order.id, customer_id=order.customer_id, total=order.totals.total)
        )
        logger.info("order placed", extra={"order_id": order.id, "total": str(order.totals.total)})
        return order

    @staticmethod
    def _price(lines: tuple[OrderLine, ...], policy: DiscountPolicy) -> PricedTotals:
        return PricedTotals(subtotal=subtotal_of(lines), discount=policy.discount_for(lines))
