import pytest
from pydantic import ValidationError

from ticket_triage.config import Backend, Settings


def test_defaults_run_offline() -> None:
    assert Settings(_env_file=None).backend is Backend.RULES


def test_reads_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIAGE_BACKEND", "langgraph")
    monkeypatch.setenv("TRIAGE_TIMEOUT_SECONDS", "15")

    settings = Settings(_env_file=None)

    assert settings.backend is Backend.LANGGRAPH
    assert settings.timeout_seconds == 15


def test_adk_backend_requires_a_model() -> None:
    with pytest.raises(ValidationError, match="TRIAGE_ADK_MODEL"):
        Settings(_env_file=None, backend=Backend.ADK)


@pytest.mark.parametrize("field", [{"timeout_seconds": 0}, {"max_retries": 9}])
def test_out_of_range_values_are_rejected(field: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **field)  # type: ignore[arg-type]


def test_settings_are_immutable() -> None:
    settings = Settings(_env_file=None)

    with pytest.raises(ValidationError):
        settings.backend = Backend.ADK  # type: ignore[misc]
