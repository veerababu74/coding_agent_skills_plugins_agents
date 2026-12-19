"""Triage with a Google ADK ``LlmAgent`` run by a ``Runner``.

Production features shown:

* ``output_schema=TriageOutput`` plus ``output_key``: ADK validates the reply and
  stores it in session state; the adapter reads state, not the event stream
  (a retried attempt also emits an error event that looks final).
* ``retry_config`` and ``timeout`` on the agent: transient model errors are
  retried with backoff; a slow call is cut off.
* ``include_contents="none"``: each ticket is judged on its own, no chat history.
* Sessions come from a ``BaseSessionService``: in-memory here, ``DatabaseSessionService``
  or ``VertexAiSessionService`` in production.

The model is any ADK model: a Gemini id string, or ``LiteLlm(model=...)`` for
other providers.
"""

from typing import Final

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService
from google.adk.workflow import RetryConfig
from google.genai import types

from ticket_triage.application.prompts import TRIAGE_INSTRUCTIONS, render_ticket
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Ticket, Triage
from ticket_triage.infrastructure.schemas import TriageOutput, parse_triage

APP_NAME: Final = "ticket_triage"
OUTPUT_KEY: Final = "triage"
TRANSIENT_ERRORS: Final[list[str | type[BaseException]]] = [TimeoutError, ConnectionError]
MODEL_RETRY: Final = RetryConfig(max_attempts=3, initial_delay=1.0, exceptions=TRANSIENT_ERRORS)


def build_triage_agent(
    model: str | BaseLlm, *, timeout_seconds: float, retry: RetryConfig = MODEL_RETRY
) -> LlmAgent:
    """Build the agent once (in bootstrap)."""
    return LlmAgent(
        name=APP_NAME,
        description="Decides category and priority for a support ticket.",
        model=model,
        instruction=TRIAGE_INSTRUCTIONS,
        output_schema=TriageOutput,
        output_key=OUTPUT_KEY,
        include_contents="none",
        retry_config=retry,
        timeout=timeout_seconds,
    )


class AdkTriager:
    """``Triager`` port on an ADK runner; one session per ticket."""

    name = "adk"

    def __init__(self, runner: Runner, sessions: BaseSessionService) -> None:
        """Use a runner built with ``auto_create_session=True`` over ``sessions``."""
        self._runner = runner
        self._sessions = sessions

    async def triage(self, ticket: Ticket) -> Triage:
        """Run the agent and read its validated output from session state."""
        session_id = f"ticket-{ticket.id}"
        message = types.Content(
            role="user", parts=[types.Part(text=render_ticket(ticket.subject, ticket.body))]
        )
        try:
            async for _event in self._runner.run_async(
                user_id=ticket.customer_id, session_id=session_id, new_message=message
            ):
                pass  # events go to tracing/plugins; the result is in session state
            session = await self._sessions.get_session(
                app_name=self._runner.app_name, user_id=ticket.customer_id, session_id=session_id
            )
        except Exception as exc:
            raise TriageUnavailableError(f"ADK agent failed: {type(exc).__name__}") from exc
        if session is None or OUTPUT_KEY not in session.state:
            raise TriageUnavailableError("ADK agent finished without a triage")
        return parse_triage(session.state[OUTPUT_KEY], ticket, decided_by=self.name)


def build_runner(agent: LlmAgent, sessions: BaseSessionService) -> Runner:
    """The runner that drives ``agent``; sessions are created on first use."""
    return Runner(
        app_name=APP_NAME, agent=agent, session_service=sessions, auto_create_session=True
    )
