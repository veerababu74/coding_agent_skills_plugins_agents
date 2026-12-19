"""Composition root: the one place that picks concrete adapters and wires them.

The chat model is built as a stack of decorators around each Claude model::

    FallbackChatModel(            # next model when one is unavailable
        CircuitBreakerChatModel(  # stop calling a model that keeps failing
            InstrumentedChatModel(  # span + latency/tokens/cost metrics
                AnthropicChatModel(client, "claude-opus-5-5"))),  # SDK retries inside
        ...same for "claude-sonnet-5-5"...)
"""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

import anthropic
from opentelemetry import metrics

from support_assistant.application.agent import AgentLimits, Approver, SupportAgent
from support_assistant.application.answer_question import AnswerQuestion
from support_assistant.application.ingest import IngestDocuments
from support_assistant.application.tools import OpenSupportTicket, SearchKnowledgeBase
from support_assistant.config import Settings
from support_assistant.domain.ports import ChatModel, Retriever
from support_assistant.infrastructure.anthropic_chat import AnthropicChatModel, AnthropicOptions
from support_assistant.infrastructure.documents import load_markdown
from support_assistant.infrastructure.offline_chat import ExtractiveChatModel
from support_assistant.infrastructure.resilience import (
    BreakerPolicy,
    CircuitBreakerChatModel,
    FallbackChatModel,
)
from support_assistant.infrastructure.retrieval import (
    BM25Index,
    HashingEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
)
from support_assistant.infrastructure.telemetry import (
    Exporter,
    InstrumentedChatModel,
    Price,
    Telemetry,
    setup_telemetry,
)
from support_assistant.infrastructure.tickets import InMemoryTicketDesk
from support_assistant.logging_config import configure_logging as _configure_logging

QUIET_LOGGERS = {"uvicorn.access": "WARNING", "httpx": "WARNING", "anthropic": "WARNING"}

ContentMode = Literal["metadata_only", "content"]
CONTENT_MODES: Mapping[str, ContentMode] = {"metadata_only": "metadata_only", "content": "content"}

ChatModelFactory = Callable[[Settings, "anthropic.Anthropic | None"], ChatModel]


@dataclass(frozen=True, slots=True)
class Container:
    """Wired application objects handed to the interfaces layer."""

    settings: Settings
    model: ChatModel
    retriever: Retriever
    answer_question: AnswerQuestion
    ingest: IngestDocuments
    tickets: InMemoryTicketDesk

    def agent(self, approver: Approver | None = None) -> SupportAgent:
        """A new agent per conversation; tools share the container's stores."""
        tools = (SearchKnowledgeBase(self.retriever), OpenSupportTicket(self.tickets))
        return SupportAgent(self.model, tools, time.monotonic, approver, AgentLimits())


def configure_observability(settings: Settings) -> Telemetry | None:
    """Logging and telemetry, once per process, before the first LLM call."""
    _configure_logging(
        level=settings.log_level,
        json_output=settings.log_json,
        service=settings.service_name,
        quiet_loggers=QUIET_LOGGERS,
    )
    exporter = Exporter(settings.telemetry)
    if exporter is Exporter.NONE:
        return None
    return setup_telemetry(settings.service_name, exporter)


def build_client(settings: Settings) -> anthropic.Anthropic:
    """One SDK client per process: explicit timeout and retries, native OTel spans.

    Credentials come from ``ANTHROPIC_API_KEY`` or an ``ant auth login`` profile.
    """
    return anthropic.Anthropic(
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        open_telemetry=sdk_tracing(settings),
    )


def sdk_tracing(settings: Settings) -> anthropic.OpenTelemetryOptions | Literal[False]:
    """The SDK's own spans: off without telemetry; prompts recorded only if asked."""
    if settings.telemetry == Exporter.NONE:
        return False
    try:
        mode = CONTENT_MODES[settings.trace_content]
    except KeyError:
        raise ValueError(f"APP_TRACE_CONTENT must be one of {sorted(CONTENT_MODES)}") from None
    return {"traces": {"content_mode": mode}}


def prices(settings: Settings) -> Mapping[str, Price]:
    """Price table for cost metrics."""
    return {model: Price(i, o) for model, (i, o) in settings.prices.items()}


def instrument(model: ChatModel, settings: Settings) -> ChatModel:
    """Add tracing and metrics to ``model``."""
    meter = metrics.get_meter("support_assistant")
    return InstrumentedChatModel(model, meter, time.perf_counter, prices(settings))


def claude_chain(settings: Settings, client: anthropic.Anthropic | None) -> ChatModel:
    """Fallback chain over the configured Claude models."""
    client = client or build_client(settings)
    options = AnthropicOptions(settings.server_fallbacks, settings.llm_effort)
    policy = BreakerPolicy(settings.breaker_failures, settings.breaker_reset_seconds)
    return FallbackChatModel(
        [
            CircuitBreakerChatModel(
                instrument(AnthropicChatModel(client, model_id, options), settings),
                time.monotonic,
                policy,
            )
            for model_id in settings.llm_models
        ]
    )


def offline_model(settings: Settings, client: anthropic.Anthropic | None) -> ChatModel:  # noqa: ARG001
    """Deterministic extractive model; no key or network needed."""
    return instrument(ExtractiveChatModel(), settings)


# Strategy registry: a new provider is one function plus one line here.
PROVIDERS: Mapping[str, ChatModelFactory] = {
    "anthropic": claude_chain,
    "offline": offline_model,
}


def build_chat_model(settings: Settings, client: anthropic.Anthropic | None = None) -> ChatModel:
    """The configured provider's chat model."""
    try:
        factory = PROVIDERS[settings.llm_provider]
    except KeyError:
        raise ValueError(f"unknown LLM provider {settings.llm_provider!r}") from None
    return factory(settings, client)


def build_container(
    settings: Settings | None = None, client: anthropic.Anthropic | None = None
) -> Container:
    """Wire everything and index the help center. Tests may pass a mock-backed client."""
    resolved = settings or Settings.from_env()
    embedder = HashingEmbedder()
    vectors, keywords = InMemoryVectorStore(), BM25Index()
    retriever = HybridRetriever(embedder, vectors, keywords)
    ingest = IngestDocuments(embedder, vectors, keywords)
    if resolved.docs_dir.is_dir():
        ingest.execute(load_markdown(resolved.docs_dir))
    model = build_chat_model(resolved, client)
    return Container(
        settings=resolved,
        model=model,
        retriever=retriever,
        answer_question=AnswerQuestion(retriever, model),
        ingest=ingest,
        tickets=InMemoryTicketDesk(),
    )
