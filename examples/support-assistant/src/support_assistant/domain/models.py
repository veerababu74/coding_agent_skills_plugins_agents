"""Provider-neutral value objects for chat, retrieval and answers.

Nothing here knows about Anthropic, OpenAI or any framework: adapters translate
these types to and from a provider's wire format, so the rest of the code never
changes when a provider does.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum


class Role(StrEnum):
    """Who wrote a message."""

    USER = "user"
    ASSISTANT = "assistant"


class StopReason(StrEnum):
    """Why the model stopped. Always check it before trusting the text."""

    END_TURN = "end_turn"
    MAX_TOKENS = "max_tokens"
    TOOL_USE = "tool_use"
    REFUSAL = "refusal"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class ToolCall:
    """The model asking to run a tool."""

    id: str
    name: str
    arguments: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class ToolResult:
    """The outcome of a tool call, sent back to the model.

    ``is_error`` tells the model the call failed so it can recover, instead of
    the whole request failing.
    """

    call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True, slots=True)
class Message:
    """One conversation turn.

    Attributes:
        role: Author of the turn.
        text: Plain text of the turn (may be empty for pure tool turns).
        tool_calls: Tools the assistant asked for in this turn.
        tool_results: Results answering the previous turn's tool calls.
        provider_state: Opaque blocks an adapter needs replayed unchanged on
            the next request (for example Claude's thinking blocks). Other
            code must never inspect or edit it.
    """

    role: Role
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_results: tuple[ToolResult, ...] = ()
    provider_state: tuple[object, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """What the model is told about a tool."""

    name: str
    description: str
    input_schema: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class ChatRequest:
    """Everything a chat model needs for one call.

    ``system`` holds trusted instructions only. User input and retrieved text go
    in ``messages`` so they cannot override those instructions.
    """

    system: str
    messages: tuple[Message, ...]
    max_tokens: int = 2048
    tools: tuple[ToolSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class Usage:
    """Tokens billed for a call."""

    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )

    @property
    def total_tokens(self) -> int:
        """Input plus output tokens."""
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class ChatResponse:
    """A model's reply, already validated by the adapter.

    Attributes:
        message: The assistant turn to append to the conversation.
        stop_reason: Why generation stopped.
        model: The model that actually answered (may be a fallback).
        usage: Tokens billed.
        refusal_category: Set when ``stop_reason`` is ``REFUSAL``.
        fallback_used: True when a fallback model produced this reply.
    """

    message: Message
    stop_reason: StopReason
    model: str
    usage: Usage = field(default_factory=Usage)
    refusal_category: str | None = None
    fallback_used: bool = False

    @property
    def text(self) -> str:
        """The reply text."""
        return self.message.text


@dataclass(frozen=True, slots=True)
class Document:
    """A source document before chunking."""

    id: str
    title: str
    text: str
    tenant: str = "public"


@dataclass(frozen=True, slots=True)
class Chunk:
    """A retrievable piece of a document. ``tenant`` keeps customers' data apart."""

    id: str
    document_id: str
    title: str
    text: str
    tenant: str = "public"


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    """A chunk with its retrieval score (higher is better)."""

    chunk: Chunk
    score: float


class AnswerStatus(StrEnum):
    """How an answer was produced, so callers and dashboards can tell them apart."""

    ANSWERED = "answered"
    NO_CONTEXT = "no_context"  # nothing relevant was found: we say "I don't know"
    REFUSED = "refused"  # the model declined for safety reasons
    DEGRADED = "degraded"  # every model was down: we return the best passages instead
    TRUNCATED = "truncated"  # hit max_tokens; the text is incomplete


@dataclass(frozen=True, slots=True)
class Citation:
    """A source the answer relies on."""

    chunk_id: str
    document_id: str
    title: str


@dataclass(frozen=True, slots=True)
class Answer:
    """What the assistant returns to a user."""

    text: str
    status: AnswerStatus
    citations: tuple[Citation, ...] = ()
    model: str | None = None
    fallback_used: bool = False
    usage: Usage = field(default_factory=Usage)
