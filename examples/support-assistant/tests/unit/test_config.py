from pathlib import Path

import pytest

from support_assistant.config import DEFAULT_MODELS, Environment, Settings


def test_defaults_are_offline_and_safe() -> None:
    settings = Settings.from_env()
    assert settings.llm_provider == "offline"
    assert settings.llm_models == DEFAULT_MODELS
    assert settings.trace_content == "metadata_only"
    assert settings.server_fallbacks


def test_reads_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("APP_LLM_MODELS", "claude-sonnet-5-5, ,claude-haiku-5-5")
    monkeypatch.setenv("APP_LLM_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("APP_LLM_EFFORT", "low")
    monkeypatch.setenv("APP_SERVER_FALLBACKS", "false")
    monkeypatch.setenv("APP_DOCS_DIR", str(tmp_path))
    settings = Settings.from_env()
    assert settings.environment is Environment.PRODUCTION
    assert settings.log_json
    assert settings.llm_models == ("claude-sonnet-5-5", "claude-haiku-5-5")
    assert settings.llm_timeout_seconds == 12.5
    assert settings.llm_effort == "low"
    assert not settings.server_fallbacks
    assert settings.docs_dir == tmp_path
