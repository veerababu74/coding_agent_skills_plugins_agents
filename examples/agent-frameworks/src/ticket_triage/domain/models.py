"""Tickets and triage results: immutable values the rest of the code passes around."""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import NewType

TicketId = NewType("TicketId", str)


class Category(StrEnum):
    """Which team owns the ticket."""

    BILLING = "billing"
    SHIPPING = "shipping"
    TECHNICAL = "technical"
    ACCOUNT = "account"
    OTHER = "other"


class Priority(StrEnum):
    """How fast the owning team must answer."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class ReviewStatus(StrEnum):
    """Whether a person has to confirm the triage before it is acted on."""

    AUTOMATIC = "automatic"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class Ticket:
    """A customer's support request."""

    id: TicketId
    customer_id: str
    subject: str
    body: str

    def __post_init__(self) -> None:
        """Reject tickets nobody could triage."""
        if not self.subject.strip() and not self.body.strip():
            raise ValueError("a ticket needs a subject or a body")


@dataclass(frozen=True, slots=True)
class Triage:
    """The routing decision for one ticket."""

    ticket_id: TicketId
    category: Category
    priority: Priority
    summary: str
    order_id: str | None = None
    review: ReviewStatus = ReviewStatus.AUTOMATIC
    decided_by: str = "unknown"

    def with_review(self, review: ReviewStatus) -> "Triage":
        """Return a copy with a new review status."""
        return replace(self, review=review)
