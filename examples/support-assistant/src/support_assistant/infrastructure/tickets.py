"""In-memory ``TicketDesk``; swap for Zendesk, Jira or a database adapter."""

from dataclasses import dataclass, field


@dataclass(slots=True)
class InMemoryTicketDesk:
    """Keeps tickets in a dict; idempotency keys prevent duplicates on retries."""

    tickets: dict[str, tuple[str, str]] = field(default_factory=dict)
    _by_key: dict[str, str] = field(default_factory=dict)

    def open_ticket(self, subject: str, body: str, idempotency_key: str) -> str:
        """Open a ticket, or return the existing one for a repeated key."""
        if idempotency_key in self._by_key:
            return self._by_key[idempotency_key]
        ticket_id = f"T-{len(self.tickets) + 1:05d}"
        self.tickets[ticket_id] = (subject, body)
        self._by_key[idempotency_key] = ticket_id
        return ticket_id
