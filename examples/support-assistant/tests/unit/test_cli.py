import io
from pathlib import Path

import pytest

from support_assistant.bootstrap import Container
from support_assistant.domain.models import ToolCall
from support_assistant.interfaces.cli import ConsoleApprover, main

GOLDEN = Path(__file__).parents[2] / "evals" / "golden.jsonl"


def run(container: Container, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    return main(list(argv), container, out), out.getvalue()


def test_ask_prints_answer_and_citations(offline_container: Container) -> None:
    code, output = run(offline_container, "ask", "How long does a refund take?")
    assert code == 0
    assert "5 business days" in output
    assert "[1] Refund policy (refunds#0)" in output


def test_eval_passes_on_the_golden_set(offline_container: Container) -> None:
    code, output = run(offline_container, "eval", "--dataset", str(GOLDEN))
    assert code == 0
    assert "retrieval_recall" in output


def test_eval_fails_below_threshold(offline_container: Container, tmp_path: Path) -> None:
    dataset = tmp_path / "hard.jsonl"
    dataset.write_text('{"id": "x", "question": "refund", "expected_documents": ["nope"]}\n')
    code, output = run(offline_container, "eval", "--dataset", str(dataset))
    assert code == 1
    assert "FAIL x retrieval_recall" in output


def test_agent_command_runs(offline_container: Container) -> None:
    code, output = run(offline_container, "agent", "refund?")
    assert code == 0
    assert "status=" in output


def test_main_builds_its_own_container(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("APP_LLM_PROVIDER", "offline")
    assert main(["ask", "How do I reset my password?"]) == 0
    assert "Forgot password" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("reply", "approved"), [("y", True), ("Y ", True), ("", False), ("no", False)]
)
def test_console_approver_needs_explicit_yes(reply: str, approved: bool) -> None:
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        return reply

    assert (
        ConsoleApprover(ask).approve(ToolCall("1", "open_support_ticket", {"subject": "s"}))
        is approved
    )
    assert "open_support_ticket" in prompts[0]


def test_main_with_telemetry_shuts_it_down(monkeypatch: pytest.MonkeyPatch) -> None:
    # The global tracer provider is the test one (set once per process), so we
    # only check that main sets telemetry up and flushes it on exit.
    shutdowns: list[bool] = []
    monkeypatch.setenv("APP_TELEMETRY", "console")
    monkeypatch.setattr(
        "support_assistant.infrastructure.telemetry.Telemetry.shutdown",
        lambda _self: shutdowns.append(True),
    )
    assert main(["ask", "How much does express shipping cost?"], out=io.StringIO()) == 0
    assert shutdowns == [True]
