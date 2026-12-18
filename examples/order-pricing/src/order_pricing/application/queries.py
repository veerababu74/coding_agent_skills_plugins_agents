"""Read-side use cases: fetching and paginating orders."""

from dataclasses import dataclass
from itertools import islice

from order_pricing.domain.models import Order, OrderId
from order_pricing.domain.ports import OrderReader

MAX_PAGE_SIZE = 100


@dataclass(frozen=True, slots=True)
class Page:
    """One page of a collection, offset-paginated."""

    items: tuple[Order, ...]
    limit: int
    offset: int
    has_more: bool

    @property
    def next_offset(self) -> int | None:
        """Offset of the following page, or ``None`` on the last page."""
        return self.offset + self.limit if self.has_more else None


class OrderQueries:
    """Read-only access to orders for the interfaces layer."""

    def __init__(self, orders: OrderReader) -> None:
        """Depend only on read access (Interface Segregation)."""
        self._orders = orders

    def get(self, order_id: OrderId) -> Order:
        """Return one order or raise ``OrderNotFoundError``."""
        return self._orders.get(order_id)

    def page(self, *, limit: int, offset: int) -> Page:
        """Return up to ``limit`` orders starting at ``offset``.

        Raises:
            ValueError: ``limit`` is outside 1..MAX_PAGE_SIZE or ``offset`` is negative.
        """
        if not 1 <= limit <= MAX_PAGE_SIZE or offset < 0:
            raise ValueError(f"invalid page window limit={limit} offset={offset}")
        # Fetch one extra item to learn whether another page exists without counting.
        window = tuple(islice(self._orders.list_all(), offset, offset + limit + 1))
        return Page(items=window[:limit], limit=limit, offset=offset, has_more=len(window) > limit)
