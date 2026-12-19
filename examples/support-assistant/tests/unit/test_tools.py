import pytest

from support_assistant.application.tools import OpenSupportTicket, SearchKnowledgeBase
from support_assistant.infrastructure.tickets import InMemoryTicketDesk
from tests.fakes import FakeRetriever, chunk


def test_search_returns_titled_passages_for_the_tenant() -> None:
    retriever = FakeRetriever([chunk("refunds#0", "5 days")])
    tool = SearchKnowledgeBase(retriever, tenant="acme", k=2)
    assert tool.run({"query": "refund"}) == "[Refunds#0] 5 days"
    assert retriever.queries == [("refund", 2, "acme")]


def test_search_says_when_nothing_matches() -> None:
    assert "No matching" in SearchKnowledgeBase(FakeRetriever([])).run({"query": "x"})


@pytest.mark.parametrize("arguments", [{}, {"query": ""}, {"query": 3}, {"query": "x" * 501}])
def test_search_validates_arguments(arguments: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="query"):
        SearchKnowledgeBase(FakeRetriever([])).run(arguments)


def test_ticket_needs_approval_and_is_idempotent() -> None:
    desk = InMemoryTicketDesk()
    tool = OpenSupportTicket(desk)
    first = tool.run({"subject": "Broken", "body": "Screen cracked"})
    again = tool.run({"subject": "Broken", "body": "Screen cracked"})
    other = tool.run({"subject": "Late", "body": "Where is it"})
    assert tool.requires_approval
    assert first == again == "Opened ticket T-00001."
    assert other == "Opened ticket T-00002."
    assert len(desk.tickets) == 2


def test_tool_schemas_are_strict() -> None:
    for schema in (SearchKnowledgeBase.input_schema, OpenSupportTicket.input_schema):
        assert schema["additionalProperties"] is False
