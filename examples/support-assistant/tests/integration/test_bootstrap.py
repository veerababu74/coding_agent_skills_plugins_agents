"""End to end through the real wiring: fallback chain, breakers and the Claude SDK."""

from pathlib import Path

import pytest

from support_assistant.bootstrap import build_chat_model, build_client, build_container
from support_assistant.config import Settings
from support_assistant.domain.models import AnswerStatus
from support_assistant.infrastructure.documents import load_markdown
from tests.integration.claude_mock import FakeClaude, always, error, message, ok

QUESTION = "How long does a refund take?"
CLAUDE = Settings(llm_provider="anthropic", llm_models=("claude-opus-5-5", "claude-sonnet-5-5"))


def claude_text(text: str, model: str) -> FakeClaude:
    return FakeClaude([always(ok(message([{"type": "text", "text": text}], model=model)))])


def test_answers_through_claude_with_citations() -> None:
    fake = claude_text("Refunds take 5 business days [1].", "claude-opus-5-5")
    container = build_container(CLAUDE, fake.client())
    answer = container.answer_question.execute(QUESTION)
    assert answer.status is AnswerStatus.ANSWERED
    assert answer.citations[0].document_id == "refunds"
    assert "<documents>" in fake.requests[0]["messages"][0]["content"]


def test_falls_back_to_the_next_model_when_the_primary_is_down() -> None:
    def by_model(body: dict) -> object:  # type: ignore[type-arg]
        if body["model"] == "claude-opus-5-5":
            return error(529, "overloaded_error")
        return ok(message([{"type": "text", "text": "5 business days [1]"}], model=body["model"]))

    fake = FakeClaude([by_model])  # type: ignore[list-item]
    answer = build_container(CLAUDE, fake.client()).answer_question.execute(QUESTION)
    assert (answer.model, answer.fallback_used) == ("claude-sonnet-5-5", True)
    assert [r["model"] for r in fake.requests] == ["claude-opus-5-5", "claude-sonnet-5-5"]


def test_degrades_when_every_model_is_down_and_breakers_then_open() -> None:
    fake = FakeClaude([always(error(503))])
    container = build_container(CLAUDE, fake.client())
    for _ in range(3):
        assert container.answer_question.execute(QUESTION).status is AnswerStatus.DEGRADED
    calls_while_closed = len(fake.requests)
    container.answer_question.execute(QUESTION)
    assert len(fake.requests) == calls_while_closed  # both breakers open: no network calls


def test_unknown_provider_is_a_config_error() -> None:
    with pytest.raises(ValueError, match="unknown LLM provider"):
        build_chat_model(Settings(llm_provider="nope"))


def test_client_has_explicit_timeout_and_retries() -> None:
    client = build_client(Settings(llm_timeout_seconds=7, llm_max_retries=1, telemetry="console"))
    assert (client.timeout, client.max_retries) == (7, 1)


def test_missing_docs_dir_starts_empty(tmp_path: Path) -> None:
    container = build_container(Settings(docs_dir=tmp_path / "missing"))
    assert container.answer_question.execute(QUESTION).status is AnswerStatus.NO_CONTEXT


def test_markdown_loader_uses_heading_or_file_name(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("# Title A\n\nBody A")
    (tmp_path / "b.md").write_text("No heading here")
    docs = load_markdown(tmp_path, tenant="acme")
    assert [(d.id, d.title, d.text, d.tenant) for d in docs] == [
        ("a", "Title A", "Body A", "acme"),
        ("b", "b", "No heading here", "acme"),
    ]
