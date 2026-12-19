import asyncio
import logging

import pytest

from tests.fakes import SlowTriager, StaticTriager, ticket
from ticket_triage.application.triage_ticket import TriageTicket, apply_review_policy
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Category, Priority, ReviewStatus, TicketId, Triage

PRIMARY = Triage(TicketId("T-1"), Category.BILLING, Priority.HIGH, "from model", decided_by="m")
FALLBACK = Triage(TicketId("T-1"), Category.OTHER, Priority.NORMAL, "from rules", decided_by="r")


def run(use_case: TriageTicket) -> Triage:
    return asyncio.run(use_case(ticket()))


def test_primary_answer_is_used_when_it_succeeds() -> None:
    fallback = StaticTriager(FALLBACK)

    result = run(TriageTicket(StaticTriager(PRIMARY), fallback, timeout_seconds=1))

    assert result == PRIMARY
    assert fallback.calls == 0


def test_fallback_answers_when_primary_is_unavailable(caplog: pytest.LogCaptureFixture) -> None:
    primary = StaticTriager(error=TriageUnavailableError("down"))

    with caplog.at_level(logging.WARNING):
        result = run(TriageTicket(primary, StaticTriager(FALLBACK), timeout_seconds=1))

    assert result == FALLBACK
    assert "using fallback" in caplog.text


def test_fallback_answers_when_primary_is_too_slow() -> None:
    result = run(TriageTicket(SlowTriager(), StaticTriager(FALLBACK), timeout_seconds=0.01))

    assert result == FALLBACK


def test_unexpected_errors_are_not_hidden_by_the_fallback() -> None:
    primary = StaticTriager(error=KeyError("bug"))

    with pytest.raises(KeyError):
        run(TriageTicket(primary, StaticTriager(FALLBACK), timeout_seconds=1))


@pytest.mark.parametrize(
    ("priority", "review", "expected"),
    [
        (Priority.URGENT, ReviewStatus.AUTOMATIC, ReviewStatus.NEEDS_REVIEW),
        (Priority.URGENT, ReviewStatus.APPROVED, ReviewStatus.APPROVED),
        (Priority.HIGH, ReviewStatus.AUTOMATIC, ReviewStatus.AUTOMATIC),
    ],
)
def test_review_policy(priority: Priority, review: ReviewStatus, expected: ReviewStatus) -> None:
    triage = Triage(TicketId("T-1"), Category.BILLING, priority, "s", review=review)

    assert apply_review_policy(triage).review is expected
