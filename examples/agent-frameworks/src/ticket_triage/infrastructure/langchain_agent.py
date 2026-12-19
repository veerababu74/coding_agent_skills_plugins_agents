"""Triage with a LangChain 1.x agent: ``create_agent`` plus middleware.

The agent may call ``lookup_order`` and must finish with a ``TriageOutput``.
Production behaviour is configured as middleware, not hand-written loops:

* ``PIIMiddleware``: customer e-mail addresses are redacted before the model sees them.
* ``ModelRetryMiddleware``: transient model errors are retried with backoff.
* ``ModelFallbackMiddleware``: then the fallback model is tried.
* ``ModelCallLimitMiddleware`` / ``ToolCallLimitMiddleware``: hard caps, so a
  confused agent cannot loop or spend without bound.
"""

from collections.abc import Sequence
from typing import Any, Final

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelFallbackMiddleware,
    ModelRetryMiddleware,
    PIIMiddleware,
    ToolCallLimitMiddleware,
)
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable, RunnableConfig
from langchain_core.tools import BaseTool, tool

from ticket_triage.application.prompts import PROMPT_VERSION, TRIAGE_INSTRUCTIONS, render_ticket
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Ticket, Triage
from ticket_triage.domain.ports import OrderLookup
from ticket_triage.infrastructure.schemas import TriageOutput, parse_triage

MAX_MODEL_CALLS: Final = 6
MAX_TOOL_CALLS: Final = 3
# Backstop only: every middleware hook is a graph step too, so this counts far more than
# model calls. ModelCallLimitMiddleware is the real cap.
RECURSION_LIMIT: Final = 100


def build_tools(orders: OrderLookup) -> list[BaseTool]:
    """Tools close over ports, so they are testable and swappable like any adapter."""

    @tool
    def lookup_order(order_id: str) -> str:
        """Return the status of an order, given its id like AB-1234."""
        status = orders.status(order_id)
        return status if status is not None else f"No order {order_id} found."

    return [lookup_order]


def build_middleware(
    fallback_model: BaseChatModel | None, *, max_retries: int, retry_delay: float = 1.0
) -> list[AgentMiddleware[Any, Any]]:
    """Order matters: redact first, then retry, then fall back, all under the limits."""
    middleware: list[AgentMiddleware[Any, Any]] = [
        PIIMiddleware("email", strategy="redact", apply_to_input=True),
        ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="error"),
        ToolCallLimitMiddleware(run_limit=MAX_TOOL_CALLS, exit_behavior="continue"),
        ModelRetryMiddleware(
            max_retries=max_retries,
            initial_delay=retry_delay,
            backoff_factor=2.0,
            on_failure="error",  # default "continue" hides the failure inside the chat
        ),
    ]
    if fallback_model is not None:
        middleware.append(ModelFallbackMiddleware(fallback_model))
    return middleware


def build_triage_agent(
    model: BaseChatModel,
    *,
    tools: Sequence[BaseTool],
    fallback_model: BaseChatModel | None = None,
    max_retries: int = 2,
    retry_delay: float = 1.0,
) -> Runnable[Any, Any]:
    """Build the compiled agent once (in bootstrap); it is safe to share between requests."""
    return create_agent(
        model,
        tools=list(tools),
        system_prompt=TRIAGE_INSTRUCTIONS,
        response_format=ToolStrategy(TriageOutput),
        middleware=build_middleware(
            fallback_model, max_retries=max_retries, retry_delay=retry_delay
        ),
        name="ticket_triage",
    )


class LangChainTriager:
    """``Triager`` port on a LangChain agent."""

    name = "langchain"

    def __init__(self, agent: Runnable[Any, Any]) -> None:
        """Use a compiled agent from ``build_triage_agent``."""
        self._agent = agent

    async def triage(self, ticket: Ticket) -> Triage:
        """Run the agent; any framework or provider error becomes ``TriageUnavailableError``."""
        config: RunnableConfig = {
            "run_name": "triage_ticket",
            "tags": ["ticket-triage", self.name],
            "metadata": {"ticket_id": ticket.id, "prompt_version": PROMPT_VERSION},
            "recursion_limit": RECURSION_LIMIT,
        }
        message = {"role": "user", "content": render_ticket(ticket.subject, ticket.body)}
        try:
            state = await self._agent.ainvoke({"messages": [message]}, config=config)
        except Exception as exc:
            raise TriageUnavailableError(f"LangChain agent failed: {type(exc).__name__}") from exc
        return parse_triage(state.get("structured_response"), ticket, decided_by=self.name)
