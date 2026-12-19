"""A fake Messages API behind the real Anthropic SDK (``httpx2.MockTransport``).

Tests exercise the real client: request building, headers, retries, response
parsing and exception types. Only the network is replaced.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import anthropic
import httpx2

Handler = Callable[[dict[str, Any]], httpx2.Response]


def message(
    content: list[dict[str, Any]] | None = None,
    stop_reason: str = "end_turn",
    model: str = "claude-opus-5-5",
    **extra: Any,
) -> dict[str, Any]:
    """A Messages API response body."""
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content if content is not None else [{"type": "text", "text": "hello"}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 5},
        **extra,
    }


def ok(body: dict[str, Any]) -> httpx2.Response:
    return httpx2.Response(200, json=body, headers={"request-id": "req_test"})


def error(status: int, kind: str = "api_error") -> httpx2.Response:
    body = {"type": "error", "error": {"type": kind, "message": "boom"}}
    return httpx2.Response(status, json=body, headers={"request-id": "req_err"})


@dataclass(slots=True)
class FakeClaude:
    """Answers each request with the next handler (the last one repeats)."""

    handlers: list[Handler]
    requests: list[dict[str, Any]] = field(default_factory=list)
    headers: list[httpx2.Headers] = field(default_factory=list)

    def _serve(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        self.headers.append(request.headers)
        handler = self.handlers.pop(0) if len(self.handlers) > 1 else self.handlers[0]
        return handler(body)

    def client(self, max_retries: int = 0) -> anthropic.Anthropic:
        transport = httpx2.MockTransport(self._serve)
        return anthropic.Anthropic(
            api_key="test-key",
            timeout=5.0,
            max_retries=max_retries,
            http_client=anthropic.DefaultHttpxClient(transport=transport),
            open_telemetry=False,
        )


def always(response: httpx2.Response) -> Handler:
    return lambda _body: response
