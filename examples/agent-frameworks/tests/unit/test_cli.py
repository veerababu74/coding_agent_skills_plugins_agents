import json

import pytest

from ticket_triage.interfaces.cli import EXIT_OK, EXIT_USAGE, main


def test_cli_prints_the_triage_as_json(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRIAGE_BACKEND", "rules")

    code = main(["--subject", "Charged twice", "--body", "order AB-1234 charged twice"])

    output = json.loads(capsys.readouterr().out)
    assert code == EXIT_OK
    assert output["category"] == "billing"
    assert output["review"] == "needs_review"


def test_cli_rejects_an_empty_ticket(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == EXIT_USAGE
    assert "subject or a body" in capsys.readouterr().err


def test_cli_rejects_bad_settings(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRIAGE_BACKEND", "adk")

    assert main(["--subject", "hi"]) == EXIT_USAGE
    assert "TRIAGE_ADK_MODEL" in capsys.readouterr().err
