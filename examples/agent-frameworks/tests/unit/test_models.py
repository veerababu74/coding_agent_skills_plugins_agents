import pytest

from ticket_triage.domain.models import Category, Priority, ReviewStatus, Ticket, TicketId, Triage


def test_ticket_needs_a_subject_or_body() -> None:
    with pytest.raises(ValueError, match="subject or a body"):
        Ticket(TicketId("T-1"), "c-1", " ", "")


def test_with_review_returns_a_new_value() -> None:
    triage = Triage(TicketId("T-1"), Category.OTHER, Priority.LOW, "hello")

    reviewed = triage.with_review(ReviewStatus.APPROVED)

    assert reviewed.review is ReviewStatus.APPROVED
    assert triage.review is ReviewStatus.AUTOMATIC
