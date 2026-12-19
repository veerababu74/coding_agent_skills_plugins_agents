"""A bounded tool-using agent.

Agents fail in ways single calls don't: they loop, burn tokens, call tools with
bad arguments, or take actions nobody approved. This loop guards against each:

* Hard limits on steps, tokens and wall-clock time (``AgentLimits``).
* Unknown tools, bad arguments and tool crashes become ``is_error`` results the
  model can recover from, never an unhandled exception.
* Tools with side effects run only if the ``Approver`` says yes.
* Tool output is truncated so one result cannot flood the context.
* Every step and tool call is a trace span.

Prefer a single call or a fixed workflow when they are enough; use an agent
only when the steps genuinely cannot be known in advance.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from opentelemetry import trace

from support_assistant.application.prompts import AGENT_PROMPT, PromptTemplate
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
from support_assistant.domain.ports import ChatModel, MonotonicClock, Tool

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class AgentStatus(StrEnum):
    """How a run ended."""

    COMPLETED = "completed"
    REFUSED = "refused"
    TRUNCATED = "truncated"
    STEP_LIMIT = "step_limit"
    BUDGET_LIMIT = "budget_limit"  # token budget used up
    TIME_LIMIT = "time_limit"


@dataclass(frozen=True, slots=True)
class AgentLimits:
    """Hard stops. Pick them from evals: generous enough for real tasks, no more."""

    max_steps: int = 8
    max_total_tokens: int = 60_000
    max_seconds: float = 120.0
    max_tool_output_chars: int = 4_000
    max_tokens_per_step: int = 2_048


@dataclass(frozen=True, slots=True)
class AgentResult:
    """The final answer plus what it took to get there."""

    text: str
    status: AgentStatus
    steps: int
    usage: Usage
    tool_calls: tuple[str, ...] = field(default=())


class Approver(Protocol):
    """Decides whether a tool with side effects may run."""

    def approve(self, call: ToolCall) -> bool:
        """Return True to run ``call``."""
        ...


class DenyAll:
    """Safe default: nothing with side effects runs without an explicit approver."""

    def approve(self, call: ToolCall) -> bool:  # noqa: ARG002
        """Always deny."""
        return False


@dataclass(slots=True)
class _Run:
    """Mutable state of one run, kept out of the agent so the agent stays reusable."""

    messages: list[Message]
    started: float
    steps: int = 0
    usage: Usage = field(default_factory=Usage)
    tool_calls: list[str] = field(default_factory=list)


class SupportAgent:
    """Runs the model-tool loop until the model finishes or a limit is hit."""

    def __init__(
        self,
        model: ChatModel,
        tools: Sequence[Tool],
        clock: MonotonicClock,
        approver: Approver | None = None,
        limits: AgentLimits | None = None,
    ) -> None:
        """Inject the model, the tools and the policies."""
        self._model = model
        self._tools: Mapping[str, Tool] = {tool.name: tool for tool in tools}
        self._specs = tuple(ToolSpec(t.name, t.description, t.input_schema) for t in tools)
        self._clock = clock
        self._approver = approver or DenyAll()
        self._limits = limits or AgentLimits()
        self._prompt: PromptTemplate = AGENT_PROMPT

    def run(self, task: str) -> AgentResult:
        """Work on ``task`` and return the final answer."""
        run = _Run([Message(Role.USER, task)], started=self._clock())
        with tracer.start_as_current_span("agent.run") as span:
            span.set_attribute("prompt.version", self._prompt.version)
            for _ in range(self._limits.max_steps):
                if (limit := self._limit_reached(run)) is not None:
                    return self._finish(run, "", limit)
                response = self._step(run)
                if response.stop_reason is not StopReason.TOOL_USE:
                    return self._finish(run, response.text, final_status(response))
                run.messages.append(Message(Role.USER, tool_results=self._run_tools(run, response)))
            return self._finish(run, "", AgentStatus.STEP_LIMIT)

    def _limit_reached(self, run: _Run) -> AgentStatus | None:
        if run.usage.total_tokens >= self._limits.max_total_tokens:
            return AgentStatus.BUDGET_LIMIT
        if self._clock() - run.started >= self._limits.max_seconds:
            return AgentStatus.TIME_LIMIT
        return None

    def _step(self, run: _Run) -> ChatResponse:
        run.steps += 1
        with tracer.start_as_current_span("agent.step") as span:
            span.set_attribute("agent.step", run.steps)
            response = self._model.complete(
                ChatRequest(
                    system=self._prompt.system,
                    messages=tuple(run.messages),
                    max_tokens=self._limits.max_tokens_per_step,
                    tools=self._specs,
                )
            )
            span.set_attribute("agent.stop_reason", response.stop_reason)
        run.usage += response.usage
        run.messages.append(response.message)
        return response

    def _run_tools(self, run: _Run, response: ChatResponse) -> tuple[ToolResult, ...]:
        # All results for one assistant turn go back together in one user message.
        results = []
        for call in response.message.tool_calls:
            run.tool_calls.append(call.name)
            results.append(self._run_tool(call))
        return tuple(results)

    def _run_tool(self, call: ToolCall) -> ToolResult:
        with tracer.start_as_current_span("agent.tool") as span:
            span.set_attribute("tool.name", call.name)
            result = self._execute(call)
            span.set_attribute("tool.is_error", result.is_error)
            return result

    def _execute(self, call: ToolCall) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolResult(call.id, f"Unknown tool '{call.name}'.", is_error=True)
        if tool.requires_approval and not self._approver.approve(call):
            return ToolResult(
                call.id, "The action was not approved. Tell the customer.", is_error=True
            )
        try:
            output = tool.run(call.arguments)
        except ValueError as exc:
            return ToolResult(call.id, f"Invalid arguments: {exc}", is_error=True)
        except Exception:
            logger.exception("tool crashed", extra={"tool": call.name})
            return ToolResult(call.id, "The tool failed. Try another approach.", is_error=True)
        return ToolResult(call.id, output[: self._limits.max_tool_output_chars])

    def _finish(self, run: _Run, text: str, status: AgentStatus) -> AgentResult:
        logger.info(
            "agent finished",
            extra={"status": status, "steps": run.steps, "tokens": run.usage.total_tokens},
        )
        return AgentResult(text, status, run.steps, run.usage, tuple(run.tool_calls))


def final_status(response: ChatResponse) -> AgentStatus:
    """Status for a reply that did not ask for tools."""
    if response.stop_reason is StopReason.REFUSAL:
        return AgentStatus.REFUSED
    if response.stop_reason is StopReason.MAX_TOKENS:
        return AgentStatus.TRUNCATED
    return AgentStatus.COMPLETED
