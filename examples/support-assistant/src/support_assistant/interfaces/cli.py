"""Command line: ``support-assistant ask|agent|eval``.

Examples::

    support-assistant ask "How long do refunds take?"
    support-assistant agent "I want a human to look at order 1042"
    support-assistant eval --dataset evals/golden.jsonl --min-pass-rate 0.9
"""

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TextIO

from support_assistant.bootstrap import Container, build_container, configure_observability
from support_assistant.config import Settings
from support_assistant.domain.models import ToolCall
from support_assistant.evaluation.dataset import load_cases
from support_assistant.evaluation.graders import DEFAULT_GRADERS
from support_assistant.evaluation.runner import EvalReport, EvalRunner

DEFAULT_DATASET = Path("evals/golden.jsonl")
Command = Callable[[argparse.Namespace, Container, TextIO], int]


class ConsoleApprover:
    """Asks the operator before a tool with side effects runs."""

    def __init__(self, ask: Callable[[str], str] = input) -> None:
        """``ask`` shows a prompt and returns the reply (injected for tests)."""
        self._ask = ask

    def approve(self, call: ToolCall) -> bool:
        """Approve on an explicit ``y``."""
        reply = self._ask(f"Allow {call.name} with {dict(call.arguments)}? [y/N] ")
        return reply.strip().lower() == "y"


def ask(args: argparse.Namespace, container: Container, out: TextIO) -> int:
    """Answer one question with citations."""
    answer = container.answer_question.execute(args.question)
    out.write(f"{answer.text}\n\n")
    for number, citation in enumerate(answer.citations, start=1):
        out.write(f"  [{number}] {citation.title} ({citation.chunk_id})\n")
    out.write(f"status={answer.status} model={answer.model} fallback={answer.fallback_used}\n")
    return 0


def agent(args: argparse.Namespace, container: Container, out: TextIO) -> int:
    """Run the bounded agent on one task."""
    result = container.agent(ConsoleApprover()).run(args.task)
    out.write(f"{result.text}\n\nstatus={result.status} steps={result.steps} ")
    out.write(f"tools={list(result.tool_calls)} tokens={result.usage.total_tokens}\n")
    return 0


def evaluate(args: argparse.Namespace, container: Container, out: TextIO) -> int:
    """Run the golden dataset; exit 1 when a pass rate is below the threshold."""
    runner = EvalRunner(container.answer_question, container.retriever, DEFAULT_GRADERS)
    report = runner.run(load_cases(args.dataset))
    write_report(report, out)
    return 0 if report.meets(args.min_pass_rate) else 1


def write_report(report: EvalReport, out: TextIO) -> None:
    """Pass rates, then each failure with its reason."""
    for grader, rate in sorted(report.pass_rates.items()):
        out.write(f"{grader:<22} {rate:6.1%}\n")
    for case_id, grade in report.failures():
        out.write(f"FAIL {case_id} {grade.grader}: {grade.reason}\n")
    out.write(f"tokens={report.usage.total_tokens}\n")


COMMANDS: Mapping[str, Command] = {"ask": ask, "agent": agent, "eval": evaluate}


def build_parser() -> argparse.ArgumentParser:
    """Argument parser with one sub-command per use case."""
    parser = argparse.ArgumentParser(prog="support-assistant")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ask", help="answer a question").add_argument("question")
    commands.add_parser("agent", help="run the support agent").add_argument("task")
    run_eval = commands.add_parser("eval", help="run the golden dataset")
    run_eval.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    run_eval.add_argument("--min-pass-rate", type=float, default=0.9)
    return parser


def main(
    argv: Sequence[str] | None = None,
    container: Container | None = None,
    out: TextIO | None = None,
) -> int:
    """Entry point; tests pass ``argv``, a container and an output buffer."""
    args = build_parser().parse_args(argv)
    out = out or sys.stdout
    telemetry = None
    if container is None:
        settings = Settings.from_env()
        telemetry = configure_observability(settings)
        container = build_container(settings)
    try:
        return COMMANDS[args.command](args, container, out)
    finally:
        if telemetry is not None:
            telemetry.shutdown()  # flush spans before the process exits


if __name__ == "__main__":
    sys.exit(main())
