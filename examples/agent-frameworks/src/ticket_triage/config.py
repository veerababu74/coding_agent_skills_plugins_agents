"""Settings from ``TRIAGE_*`` environment variables (pydantic-settings).

Validated once at startup: a bad value stops the process with a clear
message instead of failing on the first ticket. Provider credentials are not
settings here; each SDK reads its own (``ANTHROPIC_API_KEY``, ``GOOGLE_API_KEY``).
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Backend(StrEnum):
    """Which triager answers first."""

    RULES = "rules"
    LANGCHAIN = "langchain"
    LANGGRAPH = "langgraph"
    ADK = "adk"


class Settings(BaseSettings):
    """Application settings; immutable after startup."""

    model_config = SettingsConfigDict(
        env_prefix="TRIAGE_", env_file=".env", extra="ignore", frozen=True
    )

    backend: Backend = Backend.RULES
    model: str = Field(
        default="anthropic:claude-opus-5-5",
        description="LangChain model id, provider:model (LangChain and LangGraph backends).",
    )
    fallback_model: str | None = Field(
        default="anthropic:claude-sonnet-5-5", description="Tried when the main model fails."
    )
    adk_model: str | None = Field(
        default=None, description="ADK model (a Gemini id, or set up LiteLlm); needed for adk."
    )
    adk_sessions_url: str | None = Field(
        default=None,
        description="SQLAlchemy async URL for durable ADK sessions; in-memory when unset.",
    )
    timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    max_retries: int = Field(default=2, ge=0, le=5)

    @model_validator(mode="after")
    def backend_has_a_model(self) -> Self:
        """The ADK backend has no sensible default model: require one."""
        if self.backend is Backend.ADK and not self.adk_model:
            raise ValueError("TRIAGE_ADK_MODEL is required when TRIAGE_BACKEND=adk")
        return self
