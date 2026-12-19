"""LangGraph adapter: classify, retry policy, human review with interrupt and resume."""

import asyncio

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import RetryPolicy

from tests.fakes import FailingChatModel, chat, ticket, triage_call
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Category, ReviewStatus
from ticket_triage.infrastructure.langgraph_workflow import LangGraphTriager, build_triage_graph

NO_WAIT = RetryPolicy(max_attempts=3, initial_interval=0, jitter=False, retry_on=ConnectionError)


def triager(model: object) -> LangGraphTriager:
    graph = build_triage_graph(model, InMemorySaver(), retry=NO_WAIT)  # type: ignore[arg-type]
    return LangGraphTriager(graph)


def test_non_urgent_ticket_finishes_automatically() -> None:
    result = asyncio.run(triager(chat(triage_call())).triage(ticket()))

    assert result.category is Category.BILLING
    assert result.review is ReviewStatus.AUTOMATIC
    assert result.decided_by == "langgraph"


@pytest.mark.parametrize(
    ("approved", "expected"), [(True, ReviewStatus.APPROVED), (False, ReviewStatus.REJECTED)]
)
def test_urgent_ticket_pauses_for_review_then_resumes(
    approved: bool,
    expected: ReviewStatus,
) -> None:
    workflow = triager(chat(triage_call(priority="urgent")))

    async def scenario() -> tuple[ReviewStatus, ReviewStatus]:
        paused = await workflow.triage(ticket())
        resumed = await workflow.resume(ticket(), approved=approved)
        return paused.review, resumed.review

    assert asyncio.run(scenario()) == (ReviewStatus.NEEDS_REVIEW, expected)


def test_transient_model_error_is_retried_by_the_retry_policy() -> None:
    model = FailingChatModel(responses=[triage_call()], failures=2)

    result = asyncio.run(triager(model).triage(ticket()))

    assert result.category is Category.BILLING
    assert model.calls == 3


def test_persistent_failure_becomes_triage_unavailable() -> None:
    model = FailingChatModel(responses=[triage_call()])

    with pytest.raises(TriageUnavailableError, match="LangGraph run failed"):
        asyncio.run(triager(model).triage(ticket()))
    assert model.calls == NO_WAIT.max_attempts


def test_graph_draws_as_mermaid_for_the_docs() -> None:
    graph = build_triage_graph(chat(), InMemorySaver())

    diagram = graph.get_graph().draw_mermaid()

    assert "classify" in diagram
    assert "human_review" in diagram
