"""Hand-written fakes for the ports. Simple, explicit, no mocking library."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from support_assistant.domain.models import (
    ChatRequest,
    ChatResponse,
    Chunk,
    Message,
    Role,
    ScoredChunk,
    StopReason,
    ToolCall,
    Usage,
)

Step = ChatResponse | Exception


def reply(
    text: str = "",
    stop: StopReason = StopReason.END_TURN,
    calls: Sequence[ToolCall] = (),
    model: str = "fake",
    tokens: int = 10,
) -> ChatResponse:
    """A canned model reply."""
    return ChatResponse(
        Message(Role.ASSISTANT, text, tuple(calls)), stop, model, Usage(tokens, tokens)
    )


@dataclass(slots=True)
class FakeChatModel:
    """Returns (or raises) scripted steps in order and records every request."""

    steps: list[Step]
    name: str = "fake"
    requests: list[ChatRequest] = field(default_factory=list)
    on_call: Callable[[], None] | None = None  # e.g. advance a fake clock

    def complete(self, request: ChatRequest) -> ChatResponse:
        self.requests.append(request)
        if self.on_call is not None:
            self.on_call()
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, Exception):
            raise step
        return step


@dataclass(slots=True)
class FakeClock:
    """Monotonic clock the test moves by hand."""

    now: float = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def chunk(cid: str, text: str = "text", tenant: str = "public") -> ScoredChunk:
    """A scored chunk whose document id is the part before ``#``."""
    return ScoredChunk(Chunk(cid, cid.split("#", maxsplit=1)[0], cid.title(), text, tenant), 1.0)


@dataclass(slots=True)
class FakeRetriever:
    """Returns fixed chunks and records queries."""

    results: list[ScoredChunk]
    queries: list[tuple[str, int, str]] = field(default_factory=list)

    def retrieve(self, query: str, k: int, tenant: str) -> list[ScoredChunk]:
        self.queries.append((query, k, tenant))
        return self.results[:k]


@dataclass(slots=True)
class EchoTool:
    """A tool that echoes its ``text`` argument, or fails on demand."""

    name: str = "echo"
    description: str = "Echo text."
    input_schema: Mapping[str, object] = field(default_factory=lambda: {"type": "object"})
    requires_approval: bool = False
    error: Exception | None = None
    calls: list[Mapping[str, object]] = field(default_factory=list)

    def run(self, arguments: Mapping[str, object]) -> str:
        self.calls.append(arguments)
        if self.error is not None:
            raise self.error
        return str(arguments.get("text", ""))
