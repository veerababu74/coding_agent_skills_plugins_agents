import asyncio

import pytest

from tests.fakes import ticket
from ticket_triage.domain.models import Category, Priority
from ticket_triage.infrastructure.rules import KeywordTriager


@pytest.mark.parametrize(
    ("subject", "body", "category", "priority"),
    [
        ("Charged twice", "my card was charged twice", Category.BILLING, Priority.URGENT),
        ("Where is it?", "tracking shows nothing", Category.SHIPPING, Priority.NORMAL),
        ("Login", "I cannot log in to my account", Category.ACCOUNT, Priority.HIGH),
        ("Crash", "the app shows an error", Category.TECHNICAL, Priority.NORMAL),
        ("Hello", "nice shop", Category.OTHER, Priority.NORMAL),
    ],
)
def test_keyword_triage(subject: str, body: str, category: Category, priority: Priority) -> None:
    result = asyncio.run(KeywordTriager().triage(ticket(subject, body)))

    assert (result.category, result.priority) == (category, priority)
    assert result.decided_by == "rules"


def test_keyword_triage_extracts_the_order_id() -> None:
    result = asyncio.run(KeywordTriager().triage(ticket("Late", "order ab-98765 not here")))

    assert result.order_id == "AB-98765"
    assert result.summary == "Late"
