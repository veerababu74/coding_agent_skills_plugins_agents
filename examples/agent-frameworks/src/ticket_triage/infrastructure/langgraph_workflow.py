"""Triage as an explicit LangGraph workflow, with a human review step.

Use a graph when *you* decide the steps (classify, then review if urgent)
rather than letting an agent choose. Production features shown:

* State is a ``TypedDict`` of JSON-safe values, so any checkpointer can store it.
* ``RetryPolicy`` on the model node retries transient errors only.
* A checkpointer plus ``thread_id`` makes runs resumable; ``interrupt`` pauses
  urgent tickets until a reviewer answers, then ``Command(resume=...)`` continues.
  Use ``InMemorySaver`` in tests and a durable saver (Postgres, SQLite) in production.
"""

from typing import Any, Final, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, RetryPolicy, interrupt

from ticket_triage.application.prompts import PROMPT_VERSION, TRIAGE_INSTRUCTIONS, render_ticket
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Priority, ReviewStatus, Ticket, Triage
from ticket_triage.infrastructure.schemas import TriageOutput, parse_triage

TRANSIENT_ERRORS: Final = (TimeoutError, ConnectionError)
MODEL_RETRY: Final = RetryPolicy(max_attempts=3, initial_interval=1.0, retry_on=TRANSIENT_ERRORS)
CLASSIFY: Final = "classify"
HUMAN_REVIEW: Final = "human_review"


class TriageState(TypedDict, total=False):
    """Graph state. Plain JSON values only: checkpointers serialise it."""

    subject: str
    body: str
    triage: dict[str, Any]
    review: str


def build_triage_graph(
    model: BaseChatModel,
    checkpointer: BaseCheckpointSaver[Any],
    *,
    retry: RetryPolicy = MODEL_RETRY,
) -> CompiledStateGraph[TriageState, None, TriageState, TriageState]:
    """Compile the graph once (in bootstrap): classify -> (urgent?) human_review -> end."""
    structured = model.with_structured_output(TriageOutput)

    async def classify(state: TriageState) -> TriageState:
        """Ask the model for a ``TriageOutput``; store it as JSON-safe data."""
        messages = [
            SystemMessage(TRIAGE_INSTRUCTIONS),
            HumanMessage(render_ticket(state["subject"], state["body"])),
        ]
        output = await structured.ainvoke(messages)
        return {"triage": TriageOutput.model_validate(output).model_dump(mode="json")}

    def human_review(state: TriageState) -> TriageState:
        """Pause until a reviewer answers ``True`` (approve) or ``False`` (reject)."""
        approved = interrupt({"question": "Approve this urgent triage?", **state["triage"]})
        return {"review": ReviewStatus.APPROVED if approved else ReviewStatus.REJECTED}

    graph = StateGraph(TriageState)
    graph.add_node(CLASSIFY, classify, retry_policy=retry)
    graph.add_node(HUMAN_REVIEW, human_review)
    graph.add_edge(START, CLASSIFY)
    graph.add_conditional_edges(CLASSIFY, route_after_classify, [HUMAN_REVIEW, END])
    graph.add_edge(HUMAN_REVIEW, END)
    return graph.compile(checkpointer=checkpointer, name="ticket_triage")


def route_after_classify(state: TriageState) -> str:
    """Urgent tickets wait for a person; the rest finish automatically."""
    return HUMAN_REVIEW if state["triage"]["priority"] == Priority.URGENT else END


class LangGraphTriager:
    """``Triager`` port on the triage graph; one checkpoint thread per ticket."""

    name = "langgraph"

    def __init__(
        self, graph: CompiledStateGraph[TriageState, None, TriageState, TriageState]
    ) -> None:
        """Use a graph from ``build_triage_graph``."""
        self._graph = graph

    async def triage(self, ticket: Ticket) -> Triage:
        """Run to the end, or to the review pause (then ``review`` is ``NEEDS_REVIEW``)."""
        start: TriageState = {"subject": ticket.subject, "body": ticket.body}
        return await self._run(start, ticket)

    async def resume(self, ticket: Ticket, *, approved: bool) -> Triage:
        """Continue a paused ticket with the reviewer's answer."""
        return await self._run(Command(resume=approved), ticket)

    async def _run(self, graph_input: TriageState | Command[Any], ticket: Ticket) -> Triage:
        config = thread_config(ticket)
        try:
            state = await self._graph.ainvoke(graph_input, config=config)
        except Exception as exc:
            raise TriageUnavailableError(f"LangGraph run failed: {type(exc).__name__}") from exc
        triage = parse_triage(state.get("triage"), ticket, decided_by=self.name)
        if "__interrupt__" in state:
            return triage.with_review(ReviewStatus.NEEDS_REVIEW)
        return triage.with_review(ReviewStatus(state.get("review", ReviewStatus.AUTOMATIC)))


def thread_config(ticket: Ticket) -> RunnableConfig:
    """Checkpoint thread and trace metadata for one ticket."""
    return {
        "configurable": {"thread_id": f"ticket-{ticket.id}"},
        "run_name": "triage_ticket",
        "tags": ["ticket-triage", LangGraphTriager.name],
        "metadata": {"ticket_id": ticket.id, "prompt_version": PROMPT_VERSION},
    }
