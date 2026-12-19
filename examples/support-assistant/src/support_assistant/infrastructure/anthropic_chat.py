"""``ChatModel`` adapter for Claude, using the official ``anthropic`` SDK.

What this adapter is responsible for, and nothing else:

* Translate domain messages to the Messages API and back.
* Map SDK exceptions to the domain's transient/permanent errors.
* Check ``stop_reason`` and read content blocks by ``type`` (never ``content[0]``).
* Replay Claude's own content blocks unchanged on the next turn (thinking
  blocks must round-trip) via ``Message.provider_state``.
* Turn on server-side refusal fallbacks, so a request one model declines is
  retried on another model inside the same API call.

Retries for 408/409/429/5xx and connection errors are done by the SDK itself
(``max_retries`` on the client); do not wrap this in another retry loop, or
one slow minute becomes many paid attempts.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import anthropic
from anthropic.types.beta import BetaMessage

from support_assistant.domain.errors import LLMError, LLMRequestError, LLMUnavailableError
from support_assistant.domain.models import (
    ChatRequest,
    ChatResponse,
    Message,
    Role,
    StopReason,
    ToolCall,
    ToolResult,
    ToolSpec,
    Usage,
)

logger = logging.getLogger(__name__)

SERVER_FALLBACK_BETA = "server-side-fallback-2026-07-01"
TRANSIENT_STATUS = frozenset({408, 409, 429})
STOP_REASONS: Mapping[str | None, StopReason] = {
    "end_turn": StopReason.END_TURN,
    "stop_sequence": StopReason.END_TURN,
    "max_tokens": StopReason.MAX_TOKENS,
    "tool_use": StopReason.TOOL_USE,
    "refusal": StopReason.REFUSAL,
}


@dataclass(frozen=True, slots=True)
class AnthropicOptions:
    """Per-model request options.

    Attributes:
        server_fallbacks: Retry refused requests on a fallback model server-side
            (``fallbacks="default"`` routes by refusal category).
        effort: ``low`` .. ``max``; ``None`` keeps the model's default.
    """

    server_fallbacks: bool = True
    effort: str | None = None


class AnthropicChatModel:
    """Calls one Claude model. Stack decorators around it for breakers and fallbacks."""

    def __init__(
        self, client: anthropic.Anthropic, model: str, options: AnthropicOptions | None = None
    ) -> None:
        """Use a client built once at startup with an explicit timeout and retry count."""
        self._client = client
        self._model = model
        self._options = options or AnthropicOptions()

    @property
    def name(self) -> str:
        """The model id."""
        return self._model

    def complete(self, request: ChatRequest) -> ChatResponse:
        """Send ``request``; raise a domain error on failure."""
        try:
            response = self._client.beta.messages.create(**self._params(request))
        except anthropic.APIError as exc:
            raise translate_error(exc) from exc
        logger.debug(
            "claude call done",
            extra={"model": response.model, "request_id": response._request_id},
        )
        return to_response(response)

    def _params(self, request: ChatRequest) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self._model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [to_wire(message) for message in request.messages],
        }
        if request.tools:
            params["tools"] = [tool_param(spec) for spec in request.tools]
        if self._options.effort:
            params["output_config"] = {"effort": self._options.effort}
        if self._options.server_fallbacks:
            params["betas"] = [SERVER_FALLBACK_BETA]
            params["fallbacks"] = "default"
        return params


def tool_param(spec: ToolSpec) -> dict[str, object]:
    """A strict tool definition: the API rejects inputs that break the schema."""
    return {
        "name": spec.name,
        "description": spec.description,
        "input_schema": dict(spec.input_schema),
        "strict": True,
    }


def translate_error(exc: anthropic.APIError) -> LLMError:
    """Transient errors may go to a fallback model; permanent ones must not."""
    if isinstance(exc, anthropic.APIConnectionError):  # includes timeouts
        return LLMUnavailableError(f"connection failed: {exc}")
    if isinstance(exc, anthropic.APIStatusError):
        status = exc.status_code
        message = f"HTTP {status} (request {exc.request_id})"
        if status >= 500 or status in TRANSIENT_STATUS:  # noqa: PLR2004
            return LLMUnavailableError(message)
        return LLMRequestError(message)
    return LLMUnavailableError(f"unexpected response: {exc}")


def to_wire(message: Message) -> dict[str, object]:
    """One domain message as a Messages API message."""
    if message.role is Role.ASSISTANT:
        return {"role": "assistant", "content": assistant_content(message)}
    if message.tool_results:
        return {"role": "user", "content": [tool_result_block(r) for r in message.tool_results]}
    return {"role": "user", "content": message.text}


def assistant_content(message: Message) -> list[object]:
    """Claude's own blocks unchanged when we have them, else rebuilt from the domain."""
    if message.provider_state:
        return list(message.provider_state)
    blocks: list[object] = [{"type": "text", "text": message.text}] if message.text else []
    blocks += [
        {"type": "tool_use", "id": c.id, "name": c.name, "input": dict(c.arguments)}
        for c in message.tool_calls
    ]
    return blocks


def tool_result_block(result: ToolResult) -> dict[str, object]:
    """A tool result block; ``is_error`` lets the model recover."""
    return {
        "type": "tool_result",
        "tool_use_id": result.call_id,
        "content": result.content,
        "is_error": result.is_error,
    }


def to_response(response: BetaMessage) -> ChatResponse:
    """Domain reply from an API message. Unknown block types are kept, not read."""
    texts: list[str] = []
    calls: list[ToolCall] = []
    for block in response.content:
        if block.type == "text":
            texts.append(block.text)
        elif block.type == "tool_use":
            calls.append(ToolCall(block.id, block.name, dict(block.input)))
    served_by = fallback_model(response)
    return ChatResponse(
        message=Message(Role.ASSISTANT, "".join(texts), tuple(calls), (), tuple(response.content)),
        stop_reason=STOP_REASONS.get(response.stop_reason, StopReason.OTHER),
        model=served_by or response.model,
        usage=Usage(response.usage.input_tokens, response.usage.output_tokens),
        refusal_category=response.stop_details.category if response.stop_details else None,
        fallback_used=served_by is not None,
    )


def fallback_model(response: BetaMessage) -> str | None:
    """The fallback model that served the reply, if a server-side fallback happened."""
    for iteration in response.usage.iterations or ():
        if iteration.type == "fallback_message":
            return iteration.model
    return None
