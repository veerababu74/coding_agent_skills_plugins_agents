from typing import Any

import anthropic
import httpx2
import pytest

from support_assistant.domain.errors import LLMRequestError, LLMUnavailableError
from support_assistant.domain.models import (
    ChatRequest,
    Message,
    Role,
    StopReason,
    ToolCall,
    ToolResult,
    ToolSpec,
)
from support_assistant.infrastructure.anthropic_chat import (
    SERVER_FALLBACK_BETA,
    AnthropicChatModel,
    AnthropicOptions,
)
from tests.integration.claude_mock import FakeClaude, always, error, message, ok

REQUEST = ChatRequest(system="Be brief.", messages=(Message(Role.USER, "hi"),), max_tokens=100)
TOOL = ToolSpec("lookup", "Look up.", {"type": "object", "additionalProperties": False})


def model(fake: FakeClaude, **options: object) -> AnthropicChatModel:
    return AnthropicChatModel(fake.client(), "claude-opus-5-5", AnthropicOptions(**options))  # type: ignore[arg-type]


def test_sends_a_well_formed_request_with_server_fallbacks() -> None:
    fake = FakeClaude([always(ok(message()))])
    response = model(fake).complete(REQUEST)
    body = fake.requests[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["system"] == "Be brief."
    assert body["messages"] == [{"role": "user", "content": "hi"}]
    assert body["fallbacks"] == "default"
    assert SERVER_FALLBACK_BETA in fake.headers[0]["anthropic-beta"]
    assert (response.text, response.stop_reason, response.usage.total_tokens) == (
        "hello",
        StopReason.END_TURN,
        17,
    )


def test_options_can_disable_fallbacks_and_set_effort() -> None:
    fake = FakeClaude([always(ok(message()))])
    model(fake, server_fallbacks=False, effort="low").complete(REQUEST)
    assert "fallbacks" not in fake.requests[0]
    assert fake.requests[0]["output_config"] == {"effort": "low"}


def test_tools_are_strict_and_tool_calls_are_parsed() -> None:
    content: list[dict[str, Any]] = [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "text", "text": "Let me check."},
        {"type": "tool_use", "id": "tu_1", "name": "lookup", "input": {"q": "x"}},
    ]
    fake = FakeClaude([always(ok(message(content, stop_reason="tool_use")))])
    response = model(fake).complete(ChatRequest("s", REQUEST.messages, tools=(TOOL,)))
    assert fake.requests[0]["tools"][0]["strict"] is True
    assert response.stop_reason is StopReason.TOOL_USE
    assert response.text == "Let me check."
    (call,) = response.message.tool_calls
    assert (call.id, call.name, call.arguments) == ("tu_1", "lookup", {"q": "x"})


def test_replays_claude_blocks_unchanged_and_sends_tool_results() -> None:
    content: list[dict[str, Any]] = [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "tool_use", "id": "tu_1", "name": "lookup", "input": {}},
    ]
    fake = FakeClaude([always(ok(message(content, stop_reason="tool_use"))), always(ok(message()))])
    chat = model(fake)
    first = chat.complete(REQUEST)
    follow_up = ChatRequest(
        "s",
        (
            *REQUEST.messages,
            first.message,
            Message(Role.USER, tool_results=(ToolResult("tu_1", "found", is_error=True),)),
        ),
    )
    chat.complete(follow_up)
    assistant, results = fake.requests[1]["messages"][1:]
    assert assistant["content"][0] == {"type": "thinking", "thinking": "", "signature": "sig"}
    assert results["content"] == [
        {"type": "tool_result", "tool_use_id": "tu_1", "content": "found", "is_error": True}
    ]


def test_rebuilds_assistant_turns_from_other_providers() -> None:
    turn = Message(Role.ASSISTANT, "checking", (ToolCall("t1", "lookup", {"a": 1}),))
    fake = FakeClaude([always(ok(message()))])
    model(fake).complete(ChatRequest("s", (Message(Role.USER, "q"), turn)))
    assert fake.requests[0]["messages"][1]["content"] == [
        {"type": "text", "text": "checking"},
        {"type": "tool_use", "id": "t1", "name": "lookup", "input": {"a": 1}},
    ]


def test_refusal_is_reported_with_its_category() -> None:
    body = message(
        [],
        stop_reason="refusal",
        stop_details={"type": "refusal", "category": "cyber", "explanation": "x"},
    )
    response = model(FakeClaude([always(ok(body))])).complete(REQUEST)
    assert (response.stop_reason, response.refusal_category) == (StopReason.REFUSAL, "cyber")


def test_detects_a_server_side_fallback() -> None:
    usage = {
        "input_tokens": 12,
        "output_tokens": 5,
        "iterations": [
            {
                "type": "fallback_message",
                "model": "claude-opus-4-8",
                "input_tokens": 12,
                "output_tokens": 5,
            }
        ],
    }
    body = message() | {"usage": usage}
    response = model(FakeClaude([always(ok(body))])).complete(REQUEST)
    assert (response.fallback_used, response.model) == (True, "claude-opus-4-8")


@pytest.mark.parametrize(
    ("stop", "expected"),
    [
        ("max_tokens", StopReason.MAX_TOKENS),
        ("stop_sequence", StopReason.END_TURN),
        ("pause_turn", StopReason.OTHER),
    ],
)
def test_maps_stop_reasons(stop: str, expected: StopReason) -> None:
    response = model(FakeClaude([always(ok(message(stop_reason=stop)))])).complete(REQUEST)
    assert response.stop_reason is expected


@pytest.mark.parametrize("status", [408, 409, 429, 500, 529])
def test_transient_http_errors_are_unavailable(status: int) -> None:
    with pytest.raises(LLMUnavailableError, match=str(status)):
        model(FakeClaude([always(error(status))])).complete(REQUEST)


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_permanent_http_errors_are_request_errors(status: int) -> None:
    with pytest.raises(LLMRequestError, match=str(status)):
        model(FakeClaude([always(error(status))])).complete(REQUEST)


def test_connection_errors_are_unavailable() -> None:
    def broken(_body: object) -> httpx2.Response:
        raise httpx2.ConnectError("refused")

    with pytest.raises(LLMUnavailableError, match="connection"):
        model(FakeClaude([broken])).complete(REQUEST)


def test_the_sdk_retries_transient_errors_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        anthropic.Anthropic, "_calculate_retry_timeout", lambda *_args, **_kwargs: 0.0
    )
    fake = FakeClaude([always(error(529, "overloaded_error")), always(ok(message()))])
    chat = AnthropicChatModel(fake.client(max_retries=2), "claude-opus-5-5")
    assert chat.complete(REQUEST).text == "hello"
    assert len(fake.requests) == 2


def test_name_is_the_model_id() -> None:
    assert model(FakeClaude([always(ok(message()))])).name == "claude-opus-5-5"
