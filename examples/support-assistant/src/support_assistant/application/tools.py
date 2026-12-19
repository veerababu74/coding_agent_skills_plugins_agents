"""Tools the support agent can call.

Rules every tool follows:

* A strict JSON schema, so the model cannot invent arguments.
* Validate arguments anyway and raise ``ValueError`` with a message the model
  can act on.
* Side effects are idempotent (same input, same result, no duplicates) and are
  marked ``requires_approval`` so a human or policy confirms them first.
"""

import hashlib
from collections.abc import Mapping

from support_assistant.domain.ports import Retriever, TicketDesk

MAX_SUBJECT_CHARS = 120
MAX_BODY_CHARS = 4000


def required_text(arguments: Mapping[str, object], key: str, limit: int) -> str:
    """Return a non-empty string argument no longer than ``limit``."""
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{key}' must be a non-empty string")
    if len(value) > limit:
        raise ValueError(f"'{key}' must be at most {limit} characters")
    return value.strip()


class SearchKnowledgeBase:
    """Read-only search over the help center."""

    name = "search_knowledge_base"
    description = (
        "Search the help center. Returns the most relevant passages with their titles. "
        "Use it before answering any question about policies, orders or accounts."
    )
    input_schema: Mapping[str, object] = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "What to look for."}},
        "required": ["query"],
        "additionalProperties": False,
    }
    requires_approval = False

    def __init__(self, retriever: Retriever, tenant: str = "public", k: int = 3) -> None:
        """Search only ``tenant``'s documents."""
        self._retriever = retriever
        self._tenant = tenant
        self._k = k

    def run(self, arguments: Mapping[str, object]) -> str:
        """Return the passages, or a clear 'no results' message."""
        query = required_text(arguments, "query", 500)
        results = self._retriever.retrieve(query, self._k, self._tenant)
        if not results:
            return "No matching help-center passages."
        return "\n\n".join(f"[{r.chunk.title}] {r.chunk.text}" for r in results)


class OpenSupportTicket:
    """Hands the conversation to a human. Has a side effect, so it needs approval."""

    name = "open_support_ticket"
    description = (
        "Open a ticket for a human support agent. Use only when the customer asks for a "
        "person or the help center cannot solve the problem."
    )
    input_schema: Mapping[str, object] = {
        "type": "object",
        "properties": {
            "subject": {"type": "string", "description": "One-line summary."},
            "body": {"type": "string", "description": "What the customer needs."},
        },
        "required": ["subject", "body"],
        "additionalProperties": False,
    }
    requires_approval = True

    def __init__(self, desk: TicketDesk) -> None:
        """Send tickets to ``desk``."""
        self._desk = desk

    def run(self, arguments: Mapping[str, object]) -> str:
        """Open the ticket; a retried call returns the same ticket id."""
        subject = required_text(arguments, "subject", MAX_SUBJECT_CHARS)
        body = required_text(arguments, "body", MAX_BODY_CHARS)
        key = hashlib.sha256(f"{subject}\n{body}".encode()).hexdigest()
        ticket_id = self._desk.open_ticket(subject, body, idempotency_key=key)
        return f"Opened ticket {ticket_id}."
