"""Offline stand-ins for chat models and ADK models: tests never call a provider."""

import json
from collections.abc import AsyncGenerator, Sequence
from typing import Any

from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult

from ticket_triage.domain.models import Ticket, TicketId, Triage

TRIAGE = {
    "category": "billing",
    "priority": "high",
    "summary": "Customer was charged twice for AB-1234.",
    "order_id": "AB-1234",
}


def ticket(subject: str = "Charged twice", body: str = "Order AB-1234 charged twice.") -> Ticket:
    return Ticket(TicketId("T-1"), "c-1", subject, body)


def triage_call(**overrides: Any) -> AIMessage:
    """An AI message that answers with the ``TriageOutput`` tool (structured output)."""
    args = {**TRIAGE, **overrides}
    return AIMessage(content="", tool_calls=[{"name": "TriageOutput", "args": args, "id": "out"}])


def tool_call(name: str, call_id: str = "call-1", **args: Any) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


class FakeChatModel(FakeMessagesListChatModel):
    """Replays scripted messages; accepts tools; records what it was sent."""

    seen: list[list[BaseMessage]] = []  # noqa: RUF012 - pydantic field, copied per instance

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":  # noqa: ARG002
        return self

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


class FailingChatModel(FakeChatModel):
    """Fails the first ``failures`` calls with ``error``, then replays its responses."""

    failures: int = 1_000
    error: type[Exception] = ConnectionError
    calls: int = 0

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error("model unavailable")
        return super()._generate(messages, *args, **kwargs)


def chat(*responses: BaseMessage) -> FakeChatModel:
    return FakeChatModel(responses=list(responses))


class FakeAdkModel(BaseLlm):
    """ADK model that fails ``failures`` times, then replies with ``replies`` in turn."""

    replies: Sequence[str] = (json.dumps(TRIAGE),)
    failures: int = 0
    calls: int = 0

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        del llm_request, stream
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionError("model unavailable")
        text = self.replies[min(self.calls - self.failures, len(self.replies)) - 1]
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


class StaticTriager:
    """``Triager`` that returns a fixed result or raises a fixed error."""

    def __init__(self, result: Triage | None = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls = 0

    async def triage(self, ticket: Ticket) -> Triage:  # noqa: ARG002
        self.calls += 1
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


class SlowTriager:
    """``Triager`` that never answers in time."""

    async def triage(self, ticket: Ticket) -> Triage:  # noqa: ARG002
        import asyncio  # noqa: PLC0415

        await asyncio.sleep(10)
        raise AssertionError("should have timed out")
