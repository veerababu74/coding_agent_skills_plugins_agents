import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from support_assistant.application.agent import AgentLimits, AgentStatus, SupportAgent
from support_assistant.domain.models import ChatResponse, Role, StopReason, ToolCall
from tests.fakes import EchoTool, FakeChatModel, FakeClock, Step, reply


def call(name: str = "echo", **arguments: object) -> ToolCall:
    return ToolCall(f"call-{name}", name, arguments)


def uses(*calls: ToolCall) -> ChatResponse:
    return reply(stop=StopReason.TOOL_USE, calls=calls)


class Approver:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.asked: list[ToolCall] = []

    def approve(self, call: ToolCall) -> bool:
        self.asked.append(call)
        return self.answer


def agent(steps: list[Step], tools=None, approver=None, limits=None, clock=None):  # type: ignore[no-untyped-def]
    model = FakeChatModel(steps)
    tools = [EchoTool()] if tools is None else tools
    return SupportAgent(model, tools, clock or FakeClock(), approver, limits), model


def tool_results(model: FakeChatModel, request: int = 1):  # type: ignore[no-untyped-def]
    last = model.requests[request].messages[-1]
    assert last.role is Role.USER
    return last.tool_results


def test_runs_tools_then_returns_the_final_answer() -> None:
    bot, model = agent([uses(call(text="hi")), reply("done")])
    result = bot.run("task")
    assert (result.text, result.status, result.steps) == ("done", AgentStatus.COMPLETED, 2)
    assert result.tool_calls == ("echo",)
    assert tool_results(model)[0].content == "hi"
    assert result.usage.total_tokens == 40


def test_all_results_of_one_turn_go_back_together() -> None:
    bot, model = agent([uses(call(text="a"), call(text="b")), reply("done")])
    bot.run("task")
    assert [r.content for r in tool_results(model)] == ["a", "b"]


def test_sends_tool_specs_to_the_model() -> None:
    bot, model = agent([reply("hi")])
    bot.run("task")
    assert [spec.name for spec in model.requests[0].tools] == ["echo"]


@pytest.mark.parametrize(
    ("tool", "expected"),
    [
        (EchoTool(name="other"), "Unknown tool"),
        (EchoTool(error=ValueError("'text' is required")), "Invalid arguments"),
        (EchoTool(error=RuntimeError("db down")), "The tool failed"),
    ],
)
def test_tool_failures_become_error_results(tool: EchoTool, expected: str) -> None:
    bot, model = agent([uses(call()), reply("recovered")], tools=[tool])
    assert bot.run("task").status is AgentStatus.COMPLETED
    result = tool_results(model)[0]
    assert result.is_error
    assert expected in result.content


def test_side_effects_are_denied_by_default() -> None:
    risky = EchoTool(requires_approval=True)
    bot, model = agent([uses(call(text="x")), reply("ok")], tools=[risky])
    bot.run("task")
    assert risky.calls == []
    assert tool_results(model)[0].is_error


def test_approved_side_effects_run() -> None:
    risky = EchoTool(requires_approval=True)
    approver = Approver(answer=True)
    bot, _ = agent([uses(call(text="x")), reply("ok")], tools=[risky], approver=approver)
    bot.run("task")
    assert risky.calls == [{"text": "x"}]
    assert [c.name for c in approver.asked] == ["echo"]


def test_tool_output_is_truncated() -> None:
    limits = AgentLimits(max_tool_output_chars=5)
    bot, model = agent([uses(call(text="x" * 50)), reply("ok")], limits=limits)
    bot.run("task")
    assert tool_results(model)[0].content == "xxxxx"


def test_stops_at_the_step_limit() -> None:
    bot, model = agent([uses(call(text="again"))], limits=AgentLimits(max_steps=3))
    result = bot.run("task")
    assert (result.status, result.steps, len(model.requests)) == (AgentStatus.STEP_LIMIT, 3, 3)


def test_stops_at_the_token_budget() -> None:
    bot, _ = agent([uses(call(text="x"))], limits=AgentLimits(max_total_tokens=30))
    result = bot.run("task")
    assert (result.status, result.steps) == (AgentStatus.BUDGET_LIMIT, 2)


def test_stops_at_the_time_budget() -> None:
    clock = FakeClock()
    model_steps: list[Step] = [uses(call(text="x"))]
    bot, model = agent(model_steps, limits=AgentLimits(max_seconds=10), clock=clock)
    model.on_call = lambda: clock.advance(6)
    result = bot.run("task")
    assert (result.status, result.steps) == (AgentStatus.TIME_LIMIT, 2)


@pytest.mark.parametrize(
    ("stop", "status"),
    [(StopReason.REFUSAL, AgentStatus.REFUSED), (StopReason.MAX_TOKENS, AgentStatus.TRUNCATED)],
)
def test_maps_final_stop_reasons(stop: StopReason, status: AgentStatus) -> None:
    bot, _ = agent([reply("x", stop)])
    assert bot.run("task").status is status


def test_each_step_and_tool_is_a_span(spans: InMemorySpanExporter) -> None:
    bot, _ = agent([uses(call(text="x")), reply("ok")])
    bot.run("task")
    names = [span.name for span in spans.get_finished_spans()]
    assert names.count("agent.step") == 2
    assert names.count("agent.tool") == 1
    assert "agent.run" in names
