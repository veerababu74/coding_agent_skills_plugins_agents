"""Domain events: facts about things that happened, published after the fact."""

from dataclasses import dataclass
from decimal import Decimal

from order_pricing.domain.models import CustomerId, OrderId


@dataclass(frozen=True, slots=True)
class OrderPlaced:
    """An order was successfully placed and stored."""

    order_id: OrderId
    customer_id: CustomerId
    total: Decimal
