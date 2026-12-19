import asyncio
from pathlib import Path

import pytest
from google.adk.sessions import DatabaseSessionService, InMemorySessionService

from tests.fakes import FakeAdkModel, chat, ticket, triage_call
from ticket_triage.bootstrap import (
    build_session_service,
    build_triager,
    build_use_case,
    default_chat_model,
)
from ticket_triage.config import Backend, Settings
from ticket_triage.infrastructure.adk_agent import AdkTriager
from ticket_triage.infrastructure.langchain_agent import LangChainTriager
from ticket_triage.infrastructure.langgraph_workflow import LangGraphTriager
from ticket_triage.infrastructure.rules import KeywordTriager


def settings(backend: Backend, **overrides: object) -> Settings:
    return Settings(_env_file=None, backend=backend, **overrides)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("backend", "expected"),
    [
        (Backend.RULES, KeywordTriager),
        (Backend.LANGCHAIN, LangChainTriager),
        (Backend.LANGGRAPH, LangGraphTriager),
    ],
)
def test_backend_selects_the_adapter(backend: Backend, expected: type) -> None:
    triager = build_triager(settings(backend), chat_model=lambda _name: chat(triage_call()))

    assert isinstance(triager, expected)


def test_adk_backend_uses_the_given_model() -> None:
    triager = build_triager(
        settings(Backend.ADK, adk_model="configured"), adk_model=FakeAdkModel(model="fake")
    )

    assert isinstance(triager, AdkTriager)
    assert asyncio.run(triager.triage(ticket())).decided_by == "adk"


def test_adk_backend_requires_a_model_when_settings_are_bypassed() -> None:
    unchecked = Settings.model_construct(backend=Backend.ADK, adk_model=None, timeout_seconds=1)

    with pytest.raises(ValueError, match="ADK model"):
        build_triager(unchecked)


def test_langchain_backend_without_fallback_model() -> None:
    names: list[str] = []

    def make(name: str) -> object:
        names.append(name)
        return chat(triage_call())

    build_triager(settings(Backend.LANGCHAIN, fallback_model=None), chat_model=make)  # type: ignore[arg-type]

    assert names == ["anthropic:claude-opus-5-5"]


def test_default_chat_model_builds_a_provider_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")

    model = default_chat_model("anthropic:claude-opus-5-5", timeout_seconds=5)

    assert type(model).__name__ == "ChatAnthropic"


def test_use_case_runs_end_to_end_offline() -> None:
    result = asyncio.run(build_use_case(settings(Backend.RULES))(ticket()))

    assert result.decided_by == "rules"


def test_adk_sessions_are_durable_when_a_database_url_is_set(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{tmp_path / 'sessions.db'}"
    triager = build_triager(
        settings(Backend.ADK, adk_model="configured", adk_sessions_url=url),
        adk_model=FakeAdkModel(model="fake"),
    )

    assert asyncio.run(triager.triage(ticket())).decided_by == "adk"
    assert isinstance(build_session_service(url), DatabaseSessionService)
    assert isinstance(build_session_service(None), InMemorySessionService)
