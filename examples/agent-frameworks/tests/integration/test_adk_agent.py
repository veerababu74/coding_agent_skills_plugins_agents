"""ADK adapter: structured output through session state, retry, invalid output."""

import asyncio
import json

import pytest
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import RetryConfig

from tests.fakes import TRIAGE, FakeAdkModel, ticket
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Category
from ticket_triage.infrastructure.adk_agent import AdkTriager, build_runner, build_triage_agent

NO_WAIT = RetryConfig(max_attempts=3, initial_delay=0.0, jitter=0.0, exceptions=[ConnectionError])


def triager(model: FakeAdkModel) -> AdkTriager:
    sessions = InMemorySessionService()
    agent = build_triage_agent(model, timeout_seconds=5, retry=NO_WAIT)
    return AdkTriager(build_runner(agent, sessions), sessions)


def test_agent_output_is_read_from_session_state() -> None:
    result = asyncio.run(triager(FakeAdkModel(model="fake")).triage(ticket()))

    assert result.category is Category.BILLING
    assert result.order_id == "AB-1234"
    assert result.decided_by == "adk"


def test_transient_model_error_is_retried() -> None:
    model = FakeAdkModel(model="fake", failures=2)

    result = asyncio.run(triager(model).triage(ticket()))

    assert result.category is Category.BILLING
    assert model.calls == 3


def test_persistent_failure_becomes_triage_unavailable() -> None:
    model = FakeAdkModel(model="fake", failures=10)

    with pytest.raises(TriageUnavailableError):
        asyncio.run(triager(model).triage(ticket()))


def test_reply_that_breaks_the_schema_becomes_triage_unavailable() -> None:
    model = FakeAdkModel(model="fake", replies=[json.dumps({**TRIAGE, "category": "sales"})])

    with pytest.raises(TriageUnavailableError):
        asyncio.run(triager(model).triage(ticket()))
