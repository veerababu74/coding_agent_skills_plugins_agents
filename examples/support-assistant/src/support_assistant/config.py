"""Typed settings loaded once from ``APP_*`` environment variables.

Model ids, timeouts, budgets and prices live here, not in business code, so
switching models or tightening a timeout is a config change, not a code change.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Self

ENV_PREFIX = "APP_"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
DEFAULT_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5")
DEFAULT_DOCS = Path(__file__).resolve().parents[2] / "data" / "docs"

# USD per million tokens (input, output). Check current prices before relying on cost metrics.
MODEL_PRICES: Mapping[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


class Environment(StrEnum):
    """Deployment environments."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


def env(name: str, default: str) -> str:
    """Read ``APP_<name>`` with a default."""
    return os.getenv(f"{ENV_PREFIX}{name}", default)


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable configuration.

    Attributes:
        llm_provider: ``anthropic`` calls Claude; ``offline`` needs no key.
        llm_models: Fallback chain, primary first.
        llm_timeout_seconds: Per-attempt HTTP timeout. Always set one.
        llm_max_retries: SDK retries for transient errors (with backoff).
        llm_effort: Claude effort level, or ``None`` for the model default.
        server_fallbacks: Server-side refusal fallbacks on Claude requests.
        breaker_failures: Consecutive failures that open a model's breaker.
        breaker_reset_seconds: How long an open breaker skips its model.
        telemetry: ``none``, ``console`` or ``otlp``.
        trace_content: ``metadata_only`` (safe default) or ``content``.
        docs_dir: Markdown help-center documents indexed at startup.
    """

    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    log_json: bool = False
    service_name: str = "support-assistant"
    llm_provider: str = "offline"
    llm_models: tuple[str, ...] = DEFAULT_MODELS
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 2
    llm_effort: str | None = None
    server_fallbacks: bool = True
    breaker_failures: int = 3
    breaker_reset_seconds: float = 30.0
    telemetry: str = "none"
    trace_content: str = "metadata_only"
    docs_dir: Path = DEFAULT_DOCS
    prices: Mapping[str, tuple[float, float]] = field(default_factory=lambda: dict(MODEL_PRICES))

    @classmethod
    def from_env(cls) -> Self:
        """Build settings from ``APP_*`` environment variables."""
        environment = Environment(env("ENV", Environment.DEVELOPMENT))
        default_json = "true" if environment is Environment.PRODUCTION else "false"
        models = tuple(m.strip() for m in env("LLM_MODELS", ",".join(DEFAULT_MODELS)).split(","))
        return cls(
            environment=environment,
            log_level=env("LOG_LEVEL", "INFO").upper(),
            log_json=env("LOG_JSON", default_json).lower() in TRUE_VALUES,
            llm_provider=env("LLM_PROVIDER", "offline"),
            llm_models=tuple(m for m in models if m),
            llm_timeout_seconds=float(env("LLM_TIMEOUT_SECONDS", "60")),
            llm_max_retries=int(env("LLM_MAX_RETRIES", "2")),
            llm_effort=env("LLM_EFFORT", "") or None,
            server_fallbacks=env("SERVER_FALLBACKS", "true").lower() in TRUE_VALUES,
            telemetry=env("TELEMETRY", "none"),
            trace_content=env("TRACE_CONTENT", "metadata_only"),
            docs_dir=Path(env("DOCS_DIR", str(DEFAULT_DOCS))),
        )
