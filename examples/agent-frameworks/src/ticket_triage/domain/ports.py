"""Ports: what the use case needs, written as Protocols the adapters implement."""

from typing import Protocol

from ticket_triage.domain.models import Ticket, Triage


class Triager(Protocol):
    """Decides category and priority for a ticket.

    Implemented by the rules triager and by one adapter per agent framework,
    so the use case never knows which framework (if any) is behind it.
    """

    async def triage(self, ticket: Ticket) -> Triage:
        """Return a triage, or raise ``TriageUnavailableError``."""
        ...


class OrderLookup(Protocol):
    """Read access to the order system, offered to agents as a tool."""

    def status(self, order_id: str) -> str | None:
        """Return the order status, or ``None`` for an unknown order."""
        ...
