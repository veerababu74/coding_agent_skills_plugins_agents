"""LangChain adapter against scripted fake models: tool use, limits, fallback, PII."""

import asyncio

import pytest

from tests.fakes import FailingChatModel, chat, ticket, tool_call, triage_call
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Category
from ticket_triage.infrastructure.langchain_agent import (
    MAX_MODEL_CALLS,
    LangChainTriager,
    build_tools,
    build_triage_agent,
)
from ticket_triage.infrastructure.orders import InMemoryOrderLookup

ORDERS = InMemoryOrderLookup({"AB-1234": "charged twice, refund pending"})


def triager(model: FailingChatModel | object, **kwargs: object) -> LangChainTriager:
    agent = build_triage_agent(model, tools=build_tools(ORDERS), retry_delay=0, **kwargs)  # type: ignore[arg-type]
    return LangChainTriager(agent)


def test_agent_looks_up_the_order_then_answers_structured() -> None:
    model = chat(tool_call("lookup_order", order_id="AB-1234"), triage_call())

    result = asyncio.run(triager(model).triage(ticket()))

    assert result.category is Category.BILLING
    assert result.order_id == "AB-1234"
    assert result.decided_by == "langchain"
    tool_reply = model.seen[-1][-1]
    assert "refund pending" in str(tool_reply.content)


def test_tool_reports_unknown_orders() -> None:
    (lookup,) = build_tools(ORDERS)

    assert lookup.invoke({"order_id": "ZZ-0000"}) == "No order ZZ-0000 found."


def test_customer_emails_are_redacted_before_the_model_sees_them() -> None:
    model = chat(triage_call())

    asyncio.run(triager(model).triage(ticket(body="Reply to jo@example.com please")))

    sent = str(model.seen[0][-1].content)
    assert "jo@example.com" not in sent
    assert "[REDACTED_EMAIL]" in sent


def test_transient_failure_is_retried() -> None:
    model = FailingChatModel(responses=[triage_call()], failures=1)

    result = asyncio.run(triager(model, max_retries=1).triage(ticket()))

    assert result.category is Category.BILLING
    assert model.calls == 2


def test_fallback_model_answers_when_the_main_model_fails() -> None:
    broken = FailingChatModel(responses=[triage_call()])
    fallback = chat(triage_call(category="shipping"))

    result = asyncio.run(triager(broken, fallback_model=fallback, max_retries=0).triage(ticket()))

    assert result.category is Category.SHIPPING


def test_failure_without_fallback_becomes_triage_unavailable() -> None:
    broken = FailingChatModel(responses=[triage_call()])

    with pytest.raises(TriageUnavailableError, match="LangChain agent failed"):
        asyncio.run(triager(broken, max_retries=0).triage(ticket()))


def test_model_call_limit_stops_a_looping_agent() -> None:
    looping = chat(*[tool_call("lookup_order", f"c{i}", order_id="AB-1234") for i in range(20)])

    with pytest.raises(TriageUnavailableError):
        asyncio.run(triager(looping).triage(ticket()))
    assert len(looping.seen) <= MAX_MODEL_CALLS


def test_invalid_structured_output_becomes_triage_unavailable() -> None:
    model = chat(triage_call(category="sales"), triage_call(category="sales"))

    with pytest.raises(TriageUnavailableError):
        asyncio.run(triager(model).triage(ticket()))
