"""Deterministic keyword triager: the fallback when every model is unavailable.

Cheap, offline and predictable. It is also what runs by default, so the
example works without an API key.
"""

import re
from typing import Final

from ticket_triage.domain.models import Category, Priority, Ticket, Triage

KEYWORDS: Final[dict[Category, tuple[str, ...]]] = {
    Category.BILLING: ("refund", "charged", "invoice", "payment", "card"),
    Category.SHIPPING: ("delivery", "shipping", "tracking", "parcel", "arrived"),
    Category.ACCOUNT: ("password", "login", "account", "hacked", "2fa"),
    Category.TECHNICAL: ("error", "crash", "bug", "broken", "500"),
}
URGENT_WORDS: Final = ("hacked", "charged twice", "fraud", "stolen")
HIGH_WORDS: Final = ("cannot", "can't", "blocked", "not working")
ORDER_ID: Final = re.compile(r"\b([A-Za-z]{2}-\d{4,})\b")
SUMMARY_LIMIT: Final = 280


class KeywordTriager:
    """Triage by keyword match; first matching category wins, ``OTHER`` otherwise."""

    name = "rules"

    async def triage(self, ticket: Ticket) -> Triage:
        """Never raises: this is the last line of defence."""
        text = f"{ticket.subject}\n{ticket.body}".lower()
        match = ORDER_ID.search(ticket.body) or ORDER_ID.search(ticket.subject)
        return Triage(
            ticket_id=ticket.id,
            category=_category(text),
            priority=_priority(text),
            summary=(ticket.subject or ticket.body)[:SUMMARY_LIMIT],
            order_id=match.group(1).upper() if match else None,
            decided_by=self.name,
        )


def _category(text: str) -> Category:
    for category, words in KEYWORDS.items():
        if any(word in text for word in words):
            return category
    return Category.OTHER


def _priority(text: str) -> Priority:
    if any(word in text for word in URGENT_WORDS):
        return Priority.URGENT
    if any(word in text for word in HIGH_WORDS):
        return Priority.HIGH
    return Priority.NORMAL
