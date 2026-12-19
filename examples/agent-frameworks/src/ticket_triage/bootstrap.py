"""Composition root: the only module that picks concrete classes and frameworks.

Adding a framework means one adapter module and one branch in ``build_triager``;
the use case, the domain and the other adapters stay unchanged.
"""

from collections.abc import Callable
from functools import partial

from google.adk.models import BaseLlm
from google.adk.sessions import BaseSessionService, DatabaseSessionService, InMemorySessionService
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver

from ticket_triage.application.triage_ticket import TriageTicket
from ticket_triage.config import Backend, Settings
from ticket_triage.domain.ports import OrderLookup, Triager
from ticket_triage.infrastructure import adk_agent, langchain_agent, langgraph_workflow
from ticket_triage.infrastructure.orders import InMemoryOrderLookup
from ticket_triage.infrastructure.rules import KeywordTriager

ChatModelFactory = Callable[[str], BaseChatModel]


def default_chat_model(name: str, *, timeout_seconds: float) -> BaseChatModel:
    """A chat model from a ``provider:model`` id; retries belong to the agent, not the SDK."""
    return init_chat_model(name, timeout=timeout_seconds, max_retries=0)


def build_triager(
    settings: Settings,
    *,
    chat_model: ChatModelFactory | None = None,
    adk_model: str | BaseLlm | None = None,
    orders: OrderLookup | None = None,
) -> Triager:
    """The primary triager for ``settings.backend``; tests pass fake models."""
    make_model = chat_model or partial(default_chat_model, timeout_seconds=settings.timeout_seconds)
    if settings.backend is Backend.LANGCHAIN:
        fallback = make_model(settings.fallback_model) if settings.fallback_model else None
        agent = langchain_agent.build_triage_agent(
            make_model(settings.model),
            tools=langchain_agent.build_tools(orders or InMemoryOrderLookup()),
            fallback_model=fallback,
            max_retries=settings.max_retries,
        )
        return langchain_agent.LangChainTriager(agent)
    if settings.backend is Backend.LANGGRAPH:
        graph = langgraph_workflow.build_triage_graph(make_model(settings.model), InMemorySaver())
        return langgraph_workflow.LangGraphTriager(graph)
    if settings.backend is Backend.ADK:
        sessions = build_session_service(settings.adk_sessions_url)
        agent_model = adk_model or settings.adk_model
        if agent_model is None:  # Settings already rejects this; keeps the type exact
            raise ValueError("an ADK model is required")
        adk = adk_agent.build_triage_agent(agent_model, timeout_seconds=settings.timeout_seconds)
        return adk_agent.AdkTriager(adk_agent.build_runner(adk, sessions), sessions)
    return KeywordTriager()


def build_session_service(url: str | None) -> BaseSessionService:
    """Durable ADK sessions when a database URL is set; in-memory for local runs."""
    if url:
        return DatabaseSessionService(db_url=url)
    return InMemorySessionService()


def build_use_case(settings: Settings, primary: Triager | None = None) -> TriageTicket:
    """The use case with the configured primary triager and the rules fallback."""
    return TriageTicket(
        primary or build_triager(settings),
        KeywordTriager(),
        timeout_seconds=settings.timeout_seconds,
    )
