"""Order system adapter. In-memory here; a real one would call the order service."""

from collections.abc import Mapping


class InMemoryOrderLookup:
    """Order statuses from a dict: tests and local runs."""

    def __init__(self, statuses: Mapping[str, str] | None = None) -> None:
        """Start with ``statuses`` (order id -> status)."""
        self._statuses = dict(statuses or {})

    def status(self, order_id: str) -> str | None:
        """Return the status, or ``None`` for an unknown order."""
        return self._statuses.get(order_id.strip().upper())
