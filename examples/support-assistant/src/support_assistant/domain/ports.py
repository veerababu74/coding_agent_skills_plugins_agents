"""Ports: the interfaces the application depends on.

Adapters in ``infrastructure`` implement them. Swapping Claude for another
provider, or the in-memory vector store for a real one, means writing one new
adapter and changing one line in ``bootstrap.py``.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

from support_assistant.domain.models import ChatRequest, ChatResponse, Chunk, ScoredChunk

Vector = Sequence[float]

# Returns seconds from a monotonic clock; injected so tests control time.
MonotonicClock = Callable[[], float]


class ChatModel(Protocol):
    """Anything that turns a ``ChatRequest`` into a ``ChatResponse``.

    Implementations raise ``LLMUnavailableError`` for transient failures and
    ``LLMRequestError`` for permanent ones. Decorators (circuit breaker,
    fallback chain, telemetry) implement the same port, so they stack.
    """

    @property
    def name(self) -> str:
        """A label for logs and metrics, usually the model id."""
        ...

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Send one request and return the validated reply."""
        ...


class Embedder(Protocol):
    """Turns text into vectors. The same embedder must index and query."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed each text."""
        ...


class VectorStore(Protocol):
    """Stores chunk vectors and finds the nearest ones."""

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None:
        """Insert or replace chunks by id (re-indexing is idempotent)."""
        ...

    def search(self, vector: Vector, k: int, tenant: str) -> list[ScoredChunk]:
        """Return up to ``k`` chunks of ``tenant`` by cosine similarity."""
        ...


class KeywordIndex(Protocol):
    """Lexical search (BM25). Finds exact terms, ids and codes vectors miss."""

    def upsert(self, chunks: Sequence[Chunk]) -> None:
        """Insert or replace chunks by id."""
        ...

    def search(self, query: str, k: int, tenant: str) -> list[ScoredChunk]:
        """Return up to ``k`` chunks of ``tenant`` that share terms with ``query``."""
        ...


class Retriever(Protocol):
    """Finds the chunks most relevant to a question."""

    def retrieve(self, query: str, k: int, tenant: str) -> list[ScoredChunk]:
        """Return up to ``k`` relevant chunks; empty when nothing is relevant."""
        ...


class Tool(Protocol):
    """A capability the agent can call.

    Tools validate their own arguments and raise ``ValueError`` for bad input;
    the agent turns any exception into an ``is_error`` result for the model.
    """

    name: str
    description: str
    input_schema: Mapping[str, object]
    requires_approval: bool  # True for actions with side effects (refunds, emails...)

    def run(self, arguments: Mapping[str, object]) -> str:
        """Execute the tool and return text for the model."""
        ...


class TicketDesk(Protocol):
    """Where support tickets go (Zendesk, Jira, a database...)."""

    def open_ticket(self, subject: str, body: str, idempotency_key: str) -> str:
        """Open a ticket and return its id; the same key never opens two tickets."""
        ...
