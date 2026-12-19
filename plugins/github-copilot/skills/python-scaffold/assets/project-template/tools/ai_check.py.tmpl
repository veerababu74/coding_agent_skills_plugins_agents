#!/usr/bin/env python3
"""AI/LLM code checker: flags the mistakes that make LLM features fragile in production.

Generic linters cannot tell that ``client.messages.create`` needs a timeout, that
``response.content[0].text`` crashes on a refusal or a tool call, or that a
``while True`` agent loop can burn money forever. These rules can.

Usage::

    python ai_check.py src/              # exit code 1 if anything is found
    python ai_check.py agent.py --format github

==========  ==============================================================
PCA101      LLM client created without an explicit ``timeout``
PCA102      Model id hard-coded outside configuration / composition root
PCA103      Unbounded agent loop (``while True`` / ``while ... stop_reason``)
PCA104      ``json.loads`` on model text (use structured outputs)
PCA105      ``content[0].text`` read without checking ``stop_reason``/block type
PCA106      User input formatted into the system prompt (prompt injection)
PCA107      Hand-written retry loop (sleep + LLM call) on top of SDK retries
==========  ==============================================================

Silence one finding on its line with ``# ai: ignore[PCA102] <reason>``.
Disable rules project-wide in ``[tool.pycraft.ai] disable = [...]``.
Model ids are allowed in the composition roots listed in ``DesignConfig``
(``config.py``, ``settings.py``, ``bootstrap.py``, ``main.py``...).
Stdlib only; Python 3.11+. Shares its rule engine with ``design_check``.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

from design_check import (
    DesignConfig,
    Finding,
    ModuleContext,
    Rule,
    RuleWalker,
    Scope,
    dotted_name,
    iter_python_files,
    load_config,
)

SECTION = "ai"
LLM_CLIENTS = frozenset({
    "Anthropic", "AsyncAnthropic", "AnthropicBedrock", "AsyncAnthropicBedrock",
    "AnthropicVertex", "AsyncAnthropicVertex", "AnthropicFoundry", "AsyncAnthropicFoundry",
    "OpenAI", "AsyncOpenAI", "AzureOpenAI", "AsyncAzureOpenAI",
})  # fmt: skip
TIMEOUT_KEYWORDS = frozenset({"timeout", "request_timeout", "default_request_timeout"})
# Methods that send a model request (SDKs and LangChain-style runnables, plus our own port).
LLM_CALLS = frozenset({
    "create", "stream", "parse", "complete", "acomplete", "invoke", "ainvoke",
    "generate", "agenerate", "chat", "achat",
})  # fmt: skip
# A family prefix, then a version digit or "-latest" (so package names like
# "llama-index" or "claude-agent-sdk" are not mistaken for model ids).
MODEL_ID = re.compile(
    r"^(?=.*(?:\d|-latest$))"
    r"(?:claude|gpt|o[1-9]|gemini|mistral|mixtral|llama|command|grok|deepseek)"
    r"-[a-z0-9][a-z0-9.\-:@/]*$",
    re.IGNORECASE,
)
USER_INPUT = re.compile(
    r"(?:^|_)(?:user|query|question|input|request|message|msg|prompt|text|content|body|"
    r"comment|chat|utterance)s?(?:_|$)",
    re.IGNORECASE,
)
SLEEPS = frozenset({"time.sleep", "sleep", "asyncio.sleep"})


def keyword_names(call: ast.Call) -> set[str]:
    """Names of keyword arguments; ``**kwargs`` counts as unknown (returns ``{"**"}``)."""
    return {kw.arg if kw.arg is not None else "**" for kw in call.keywords}


def calls_in(node: ast.AST) -> Iterator[ast.Call]:
    """Every call inside ``node``."""
    return (child for child in ast.walk(node) if isinstance(child, ast.Call))


def is_llm_call(call: ast.Call) -> bool:
    """``x.messages.create(...)``, ``chain.invoke(...)``, ``model.complete(...)``..."""
    return isinstance(call.func, ast.Attribute) and call.func.attr in LLM_CALLS


def mentions_model_text(node: ast.AST) -> bool:
    """True when ``node`` reads ``.text`` / ``.content`` / ``.output_text`` of something."""
    return any(
        isinstance(child, ast.Attribute) and child.attr in {"text", "content", "output_text"}
        for child in ast.walk(node)
    )


def user_input_names(node: ast.AST) -> list[str]:
    """Names in an f-string / format call / concatenation that look like user input."""
    names = [
        dotted_name(child)
        for child in ast.walk(node)
        if isinstance(child, ast.Name | ast.Attribute)
    ]
    return sorted({n for n in names if n and USER_INPUT.search(n.split(".")[-1])})


def is_formatted(node: ast.AST) -> bool:
    """An f-string, a ``.format(...)`` call or a ``+``/``%`` string expression."""
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod):
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
    )


class ClientTimeoutRule:
    """PCA101: the default timeout is minutes long; one slow call can stall a worker."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag client construction without ``timeout=``."""
        name = dotted_name(node.func).split(".")[-1]
        if name not in LLM_CLIENTS:
            return
        given = keyword_names(node)
        if given & TIMEOUT_KEYWORDS or "**" in given:
            return
        ctx.report(
            node,
            "PCA101",
            f"`{name}(...)` has no explicit timeout",
            "pass timeout=<seconds> from settings (and keep max_retries small); stream long "
            "outputs instead of raising the timeout",
        )


class HardCodedModelRule:
    """PCA102: model ids belong in configuration, so a model switch is not a code change."""

    node_types: tuple[type[ast.AST], ...] = (ast.Constant,)

    def check(self, node: ast.Constant, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag model-id string literals outside composition roots."""
        if ctx.is_composition_root or not isinstance(node.value, str):
            return
        if MODEL_ID.match(node.value):
            ctx.report(
                node,
                "PCA102",
                f"model id `{node.value}` is hard-coded",
                "read it from settings (config.py / env) and inject it; keep the fallback "
                "chain in one place",
            )


class UnboundedLoopRule:
    """PCA103: an agent loop needs hard step, token and time limits."""

    node_types: tuple[type[ast.AST], ...] = (ast.While,)

    def check(self, node: ast.While, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``while True`` / ``while <stop_reason test>`` loops that call a model."""
        forever = isinstance(node.test, ast.Constant) and bool(node.test.value)
        on_stop_reason = any(
            isinstance(n, ast.Attribute) and n.attr in {"stop_reason", "finish_reason"}
            for n in ast.walk(node.test)
        )
        if not (forever or on_stop_reason):
            return
        if any(is_llm_call(call) for stmt in node.body for call in calls_in(stmt)):
            ctx.report(
                node,
                "PCA103",
                "agent loop has no step limit: it can run (and bill) forever",
                "use `for step in range(MAX_STEPS):` and also stop on token and time "
                "budgets; return a clear 'limit reached' result",
            )


class JsonFromModelTextRule:
    """PCA104: models return invalid or truncated JSON; let the API enforce the schema."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``json.loads(<something>.text / .content)``."""
        if dotted_name(node.func) not in {"json.loads", "loads"} or not node.args:
            return
        if mentions_model_text(node.args[0]):
            ctx.report(
                node,
                "PCA104",
                "parsing model text with json.loads breaks on invalid or truncated output",
                "use structured outputs (client.messages.parse(output_format=Model) or "
                "output_config.format) or strict tool inputs; validate with Pydantic",
            )


class FirstBlockRule:
    """PCA105: the first block may be thinking, tool_use or absent (refusal)."""

    node_types: tuple[type[ast.AST], ...] = (ast.Attribute,)

    def check(self, node: ast.Attribute, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``<x>.content[0].text``."""
        value = node.value
        if (
            node.attr == "text"
            and isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Attribute)
            and value.value.attr == "content"
            and isinstance(value.slice, ast.Constant)
            and value.slice.value == 0
        ):
            ctx.report(
                node,
                "PCA105",
                "`content[0].text` assumes the first block is text",
                "check response.stop_reason first (refusal, max_tokens, tool_use), then "
                "join the blocks whose .type == 'text'",
            )


class SystemPromptInjectionRule:
    """PCA106: text in the system prompt is trusted; user input must not get there."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call, ast.Dict)

    def check(self, node: ast.Call | ast.Dict, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``system=f"...{user_input}"`` and ``{"role": "system", "content": f"..."}``."""
        for value in self._system_values(node):
            names = user_input_names(value) if is_formatted(value) else []
            if names:
                ctx.report(
                    value,
                    "PCA106",
                    f"user input {names} is formatted into the system prompt",
                    "keep the system prompt constant; put user text (escaped, inside tags "
                    "such as <question>) in a user message",
                )

    @staticmethod
    def _system_values(node: ast.Call | ast.Dict) -> list[ast.expr]:
        if isinstance(node, ast.Call):
            return [kw.value for kw in node.keywords if kw.arg in {"system", "system_prompt"}]
        pairs = {
            key.value: value
            for key, value in zip(node.keys, node.values, strict=True)
            if isinstance(key, ast.Constant) and isinstance(key.value, str)
        }
        role = pairs.get("role")
        is_system = isinstance(role, ast.Constant) and role.value in {"system", "developer"}
        return [pairs["content"]] if is_system and "content" in pairs else []


class ManualRetryRule:
    """PCA107: the SDK already retries with backoff; a second loop multiplies attempts."""

    node_types: tuple[type[ast.AST], ...] = (ast.For, ast.AsyncFor, ast.While)

    def check(
        self,
        node: ast.For | ast.AsyncFor | ast.While,
        scope: Scope,  # noqa: ARG002
        ctx: ModuleContext,
    ) -> None:
        """Flag loops that both sleep and call a model."""
        calls = [call for stmt in node.body for call in calls_in(stmt)]
        sleeps = any(dotted_name(call.func) in SLEEPS for call in calls)
        if sleeps and any(is_llm_call(call) for call in calls):
            ctx.report(
                node,
                "PCA107",
                "hand-written retry loop around an LLM call",
                "configure the client's max_retries (it backs off and honours retry-after); "
                "for availability use a fallback chain and a circuit breaker",
            )


# Registry: the single list of active rules.
RULES: tuple[type[Rule], ...] = (
    ClientTimeoutRule,
    HardCodedModelRule,
    UnboundedLoopRule,
    JsonFromModelTextRule,
    FirstBlockRule,
    SystemPromptInjectionRule,
    ManualRetryRule,
)


def load_ai_config(start: Path) -> DesignConfig:
    """Read ``[tool.pycraft.ai]`` (``disable``, ``exclude_dirs``, ``composition_roots``)."""
    return load_config(start, SECTION)


def check_source(source: str, path: Path, config: DesignConfig | None = None) -> list[Finding]:
    """Analyse one module's source text."""
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return []
    ctx = ModuleContext(path, source, config or DesignConfig(), ignore_marker=SECTION)
    RuleWalker(rule() for rule in RULES).walk(tree, ctx)
    return sorted(ctx.findings)


def check_paths(paths: Iterable[Path], config: DesignConfig | None = None) -> list[Finding]:
    """Analyse files and directories (tests are excluded by default)."""
    paths = list(paths)
    resolved = config or load_ai_config(paths[0] if paths else Path.cwd())
    findings: list[Finding] = []
    for file in iter_python_files(paths, resolved):
        try:
            source = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        findings += check_source(source, file, resolved)
    return findings


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns 1 when findings exist."""
    parser = argparse.ArgumentParser(description="Check LLM/agent code for production mistakes.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path()])
    parser.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args(argv)
    findings = check_paths(args.paths)
    for finding in findings:
        print(finding.as_github() if args.format == "github" else finding.as_text())
    if findings:
        print(f"\n{len(findings)} AI issue(s). See the python-llm-apps skill for each fix.",
              file=sys.stderr)  # fmt: skip
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
