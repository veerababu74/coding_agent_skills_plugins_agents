"""The triage use case: primary triager with a deadline, fallback, review policy."""

import asyncio
import logging

from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Priority, ReviewStatus, Ticket, Triage
from ticket_triage.domain.ports import Triager

logger = logging.getLogger(__name__)


class TriageTicket:
    """Triage one ticket; never fails because one model or framework is down.

    The primary triager (an LLM agent) gets ``timeout_seconds``. If it times
    out or raises ``TriageUnavailableError`` the fallback (rules, or a cheaper
    agent) answers instead. Urgent tickets always go to a person for review.
    """

    def __init__(self, primary: Triager, fallback: Triager, *, timeout_seconds: float) -> None:
        """Wire the triagers; built once in ``bootstrap``."""
        self._primary = primary
        self._fallback = fallback
        self._timeout_seconds = timeout_seconds

    async def __call__(self, ticket: Ticket) -> Triage:
        """Return the triage for ``ticket``."""
        try:
            async with asyncio.timeout(self._timeout_seconds):
                result = await self._primary.triage(ticket)
        except (TriageUnavailableError, TimeoutError) as exc:
            logger.warning(
                "primary triager failed, using fallback",
                extra={"ticket_id": ticket.id, "reason": type(exc).__name__},
            )
            result = await self._fallback.triage(ticket)
        return apply_review_policy(result)


def apply_review_policy(triage: Triage) -> Triage:
    """Urgent tickets need a person; anything already reviewed keeps its status."""
    if triage.priority is Priority.URGENT and triage.review is ReviewStatus.AUTOMATIC:
        return triage.with_review(ReviewStatus.NEEDS_REVIEW)
    return triage
