#!/usr/bin/env python3
"""Framework checker: outdated or fragile SQLAlchemy, Pydantic, LangChain, LangGraph, ADK, asyncio.

AI assistants often write these libraries the way they looked years ago
(SQLAlchemy 1.x, Pydantic v1, LangChain 0.x), or miss the one setting that
makes them safe in production. Each rule fires only in modules that import the
library, so ``re.compile`` or ``DataFrame.query`` are never mistaken for them.

Usage::

    python framework_check.py src/            # exit code 1 if anything is found
    python framework_check.py models.py --format github

==========  ==============================================================
PCF101      SQLAlchemy ``Column()`` attribute in a model (use ``Mapped`` + ``mapped_column``)
PCF102      ``session.query(...)`` legacy Query API (use ``select()``)
PCF103      ``declarative_base()`` (use ``class Base(DeclarativeBase)``)
PCF104      ``metadata.create_all()`` in application code (use Alembic)
PCF105      ``Float`` for a money column (use ``Numeric`` + ``Decimal``)
PCF106      ``DateTime`` without ``timezone=True``
PCF107      ``relationship(lazy="dynamic")`` (use ``WriteOnlyMapped``)
PCF201      Pydantic ``class Config`` (use ``model_config = ConfigDict(...)``)
PCF202      ``@validator`` / ``@root_validator`` (use ``field_validator`` / ``model_validator``)
PCF203      Pydantic v1 methods (``parse_obj``, ``from_orm``, ``.dict()``...)
PCF204      ``from pydantic import BaseSettings`` (use ``pydantic_settings``)
PCF205      Pydantic v1 config keys (``orm_mode``, ``allow_population_by_field_name``...)
PCF301      Removed LangChain 0.x API (``LLMChain``, ``initialize_agent``, ``langchain.memory``...)
PCF302      ``langgraph.prebuilt.create_react_agent`` (use ``langchain.agents.create_agent``)
PCF303      ``ModelRetryMiddleware`` without ``on_failure`` (default hides the failure)
PCF304      ``create_agent`` without ``ModelCallLimitMiddleware``
PCF305      ``interrupt()`` used but the graph is compiled without a checkpointer
PCF401      ADK ``LlmAgent(output_schema=...)`` without ``output_key``
PCF402      ADK ``InMemoryRunner``, or ``InMemorySessionService`` outside the composition root
PCF403      ADK ``SequentialAgent`` / ``ParallelAgent`` / ``LoopAgent`` (use ``Workflow``)
PCF501      Blocking call inside ``async def`` (``time.sleep``, ``requests``, ``subprocess``...)
PCF502      ``asyncio.create_task(...)`` result dropped (the task can vanish mid-run)
PCF503      ``CancelledError`` caught and not re-raised (breaks timeouts and shutdown)
PCF504      ``asyncio.get_event_loop()`` (use ``asyncio.run`` / ``get_running_loop``)
PCF505      ``requests`` call without ``timeout=`` (waits forever on a stuck server)
==========  ==============================================================

Silence one finding on its line with ``# frameworks: ignore[PCF104] <reason>``.
Disable rules project-wide in ``[tool.pycraft.frameworks] disable = [...]``.
Tests and ``migrations/`` are skipped by default. Stdlib only; Python 3.11+.
Shares its rule engine with ``design_check``.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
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

SECTION = "frameworks"
MONEY_NAME = re.compile(
    r"(?:^|_)(?:price|amount|total|subtotal|cost|balance|fee|tax|discount|salary|revenue|"
    r"payment|refund)s?(?:_|$)",
    re.IGNORECASE,
)
FLOAT_TYPES = frozenset({"Float", "Double", "REAL", "DOUBLE_PRECISION"})
COLUMN_CALLS = frozenset({"Column", "mapped_column"})
PYDANTIC_V1_METHODS = frozenset({
    "parse_obj", "parse_raw", "parse_file", "from_orm", "update_forward_refs", "schema_json",
})  # fmt: skip
DICT_KEYWORDS = frozenset({"include", "exclude", "by_alias", "exclude_unset", "exclude_none"})
PYDANTIC_V1_CONFIG = frozenset({
    "orm_mode", "allow_population_by_field_name", "allow_mutation", "anystr_strip_whitespace",
    "anystr_lower", "max_anystr_length", "min_anystr_length", "validate_all", "smart_union",
    "underscore_attrs_are_private", "copy_on_model_validation",
})  # fmt: skip
REMOVED_LANGCHAIN_MODULES = (
    "langchain.llms", "langchain.chains", "langchain.memory", "langchain.vectorstores",
    "langchain.document_loaders", "langchain.retrievers", "langchain.schema",
    "langchain.prompts", "langchain.text_splitter", "langchain_classic",
)  # fmt: skip
REMOVED_LANGCHAIN_NAMES = frozenset({
    "LLMChain", "ConversationChain", "RetrievalQA", "ConversationalRetrievalChain",
    "ConversationBufferMemory", "ConversationSummaryMemory", "initialize_agent",
    "AgentExecutor", "load_tools",
})  # fmt: skip
ADK_WORKFLOW_AGENTS = frozenset({"SequentialAgent", "ParallelAgent", "LoopAgent"})
# Fully qualified call -> what to use instead inside ``async def``.
BLOCKING_CALLS: dict[str, str] = {
    "time.sleep": "await asyncio.sleep(...)",
    "urllib.request.urlopen": "an async client (httpx.AsyncClient) or asyncio.to_thread(...)",
    "subprocess.run": "await asyncio.create_subprocess_exec(...)",
    "subprocess.call": "await asyncio.create_subprocess_exec(...)",
    "subprocess.check_call": "await asyncio.create_subprocess_exec(...)",
    "subprocess.check_output": "await asyncio.create_subprocess_exec(...)",
    "os.system": "await asyncio.create_subprocess_shell(...)",
}
REQUESTS_METHODS = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "request"}
)
HTTPX_SYNC_FUNCTIONS = REQUESTS_METHODS | {"stream"}


@dataclass
class ModuleFacts:
    """What the module imports and mentions; lets rules fire only where a library is used."""

    packages: set[str] = field(default_factory=set)  # "sqlalchemy", "pydantic", "langgraph"...
    modules: set[str] = field(default_factory=set)  # full dotted module names imported
    imported: dict[str, str] = field(default_factory=dict)  # local name -> "module.name"
    names: set[str] = field(default_factory=set)  # every Name id and attribute mentioned

    @classmethod
    def from_tree(cls, tree: ast.Module) -> ModuleFacts:
        """Collect imports and mentioned names in one pass."""
        facts = cls()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    facts.add_module(alias.name)
                    facts.imported[alias.asname or alias.name.split(".")[0]] = alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                facts.add_module(node.module)
                for alias in node.names:
                    facts.imported[alias.asname or alias.name] = f"{node.module}.{alias.name}"
            elif isinstance(node, ast.Name):
                facts.names.add(node.id)
            elif isinstance(node, ast.Attribute):
                facts.names.add(node.attr)
        return facts

    def add_module(self, module: str) -> None:
        """Record ``module`` and its top-level package."""
        self.modules.add(module)
        self.packages.add(module.split(".", maxsplit=1)[0])

    def uses(self, *packages: str) -> bool:
        """True when any of ``packages`` (top-level, or dotted prefixes) is imported."""
        return any(
            package in self.packages
            or any(m == package or m.startswith(f"{package}.") for m in self.modules)
            for package in packages
        )


def last_name(node: ast.AST) -> str:
    """``sa.orm.Column`` -> ``Column``; ``Column`` -> ``Column``."""
    return dotted_name(node).split(".")[-1]


def keywords(call: ast.Call) -> dict[str, ast.expr]:
    """Keyword arguments by name; ``**kwargs`` is stored under ``"**"``."""
    return {kw.arg if kw.arg is not None else "**": kw.value for kw in call.keywords}


def is_true(node: ast.expr | None) -> bool:
    """A literal ``True``."""
    return isinstance(node, ast.Constant) and node.value is True


def class_assignments(node: ast.ClassDef) -> Iterable[tuple[str, ast.expr | None, ast.stmt]]:
    """``(name, annotation, statement)`` for simple assignments in a class body."""
    for stmt in node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            yield stmt.target.id, stmt.annotation, stmt
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    yield target.id, None, stmt


def assigned_value(stmt: ast.stmt) -> ast.expr | None:
    """The right-hand side of an ``Assign`` / ``AnnAssign``."""
    return stmt.value if isinstance(stmt, ast.Assign | ast.AnnAssign) else None


class FactsRule:
    """Base for rules that need the module facts."""

    node_types: tuple[type[ast.AST], ...] = ()

    def __init__(self, facts: ModuleFacts) -> None:
        """Keep the facts of the module being checked."""
        self.facts = facts


# ------------------------------------------------------------------ SQLAlchemy


class LegacyColumnRule(FactsRule):
    """PCF101: untyped ``Column()`` attributes hide nullability and types from mypy."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag class attributes assigned ``Column(...)``."""
        if not self.facts.uses("sqlalchemy", "flask_sqlalchemy"):
            return
        for name, annotation, stmt in class_assignments(node):
            value = assigned_value(stmt)
            is_column = isinstance(value, ast.Call) and last_name(value.func) == "Column"
            typed = annotation is not None and "Mapped" in ast.unparse(annotation)
            if is_column and not typed:
                ctx.report(
                    stmt,
                    "PCF101",
                    f"`{name} = Column(...)` is the untyped 1.x declarative style",
                    f"`{name}: Mapped[<type>] = mapped_column(...)`; `Mapped[X | None]` "
                    "means nullable",
                )


class SessionQueryRule(FactsRule):
    """PCF102: the legacy Query API is superseded by ``select()`` in 2.x."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``<session>.query(...)``."""
        if not (
            self.facts.uses("sqlalchemy", "flask_sqlalchemy")
            and isinstance(node.func, ast.Attribute)
        ):
            return
        receiver = dotted_name(node.func.value).split(".")[-1].lower()
        if node.func.attr == "query" and ("session" in receiver or receiver == "db"):
            ctx.report(
                node,
                "PCF102",
                "`session.query(...)` is the legacy 1.x Query API",
                "session.scalars(select(Model).where(...)) / session.execute(select(...)); "
                "session.get(Model, id) for primary keys",
            )


class DeclarativeBaseRule:
    """PCF103: ``declarative_base()`` loses typing; subclass ``DeclarativeBase``."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def __init__(self, facts: ModuleFacts) -> None:  # noqa: ARG002 - uniform constructor
        """Needs no facts: the function name is unambiguous."""

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``declarative_base()``."""
        if last_name(node.func) == "declarative_base":
            ctx.report(
                node,
                "PCF103",
                "`declarative_base()` is the legacy base class factory",
                "class Base(DeclarativeBase): with metadata = MetaData(naming_convention=...) "
                "and a type_annotation_map",
            )


class CreateAllRule(FactsRule):
    """PCF104: the schema must change by reviewed migration, not on start-up."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``<...>.metadata.create_all(...)`` outside tests and migrations."""
        if not isinstance(node.func, ast.Attribute) or node.func.attr != "create_all":
            return
        if "metadata" in dotted_name(node.func.value).lower():
            ctx.report(
                node,
                "PCF104",
                "`metadata.create_all()` creates the schema outside migrations",
                "manage the schema with Alembic (alembic revision --autogenerate; alembic "
                "upgrade head); keep create_all for tests",
            )


class FloatMoneyRule(FactsRule):
    """PCF105: binary floats cannot store cents exactly."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag money-named columns typed ``float`` / ``Float``."""
        if not self.facts.uses("sqlalchemy", "flask_sqlalchemy", "sqlmodel"):
            return
        for name, annotation, stmt in class_assignments(node):
            if not MONEY_NAME.search(name):
                continue
            value = assigned_value(stmt)
            float_annotation = annotation is not None and re.search(
                r"\bfloat\b", ast.unparse(annotation)
            )
            float_column = isinstance(value, ast.Call) and any(
                last_name(arg) in FLOAT_TYPES
                for arg in ast.walk(value)
                if isinstance(arg, ast.Name | ast.Attribute)
            )
            if float_annotation or float_column:
                ctx.report(
                    stmt,
                    "PCF105",
                    f"money column `{name}` is a float",
                    "Mapped[Decimal] with Numeric(12, 2) (a type_annotation_map entry keeps it "
                    "consistent)",
                )


class NaiveDateTimeRule(FactsRule):
    """PCF106: naive datetimes break across time zones and daylight saving."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``DateTime`` / ``DateTime()`` passed to a column without ``timezone=True``."""
        if (
            not self.facts.uses("sqlalchemy", "flask_sqlalchemy")
            or last_name(node.func) not in COLUMN_CALLS
        ):
            return
        for arg in node.args:
            bare = isinstance(arg, ast.Name | ast.Attribute) and last_name(arg) == "DateTime"
            called = (
                isinstance(arg, ast.Call)
                and last_name(arg.func) == "DateTime"
                and not is_true(keywords(arg).get("timezone"))
            )
            if bare or called:
                ctx.report(
                    arg,
                    "PCF106",
                    "`DateTime` column without timezone=True stores naive datetimes",
                    "DateTime(timezone=True) (or a TypeDecorator that rejects naive values); "
                    "store UTC",
                )


class DynamicRelationshipRule(FactsRule):
    """PCF107: ``lazy="dynamic"`` is legacy and incompatible with asyncio."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``relationship(..., lazy="dynamic")``."""
        if (
            not self.facts.uses("sqlalchemy", "flask_sqlalchemy")
            or last_name(node.func) != "relationship"
        ):
            return
        lazy = keywords(node).get("lazy")
        if isinstance(lazy, ast.Constant) and lazy.value == "dynamic":
            ctx.report(
                node,
                "PCF107",
                '`relationship(lazy="dynamic")` is a legacy loader',
                'WriteOnlyMapped[...] for large collections; otherwise lazy="raise" plus '
                "selectinload() per query",
            )


# ------------------------------------------------------------------ Pydantic


class PydanticConfigClassRule(FactsRule):
    """PCF201: v2 configures models with ``model_config``."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag an inner ``class Config`` in a class with bases."""
        if not self.facts.uses("pydantic", "pydantic_settings") or not node.bases:
            return
        for stmt in node.body:
            if isinstance(stmt, ast.ClassDef) and stmt.name == "Config":
                ctx.report(
                    stmt,
                    "PCF201",
                    f"`class Config` inside `{node.name}` is Pydantic v1 configuration",
                    "model_config = ConfigDict(...) (SettingsConfigDict for settings)",
                )


class PydanticValidatorRule(FactsRule):
    """PCF202: v1 validator decorators are deprecated."""

    node_types: tuple[type[ast.AST], ...] = (ast.FunctionDef, ast.AsyncFunctionDef)

    def check(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        scope: Scope,  # noqa: ARG002
        ctx: ModuleContext,
    ) -> None:
        """Flag ``@validator`` and ``@root_validator``."""
        if not self.facts.uses("pydantic"):
            return
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            name = last_name(target)
            if name in {"validator", "root_validator"}:
                replacement = "model_validator" if name == "root_validator" else "field_validator"
                ctx.report(
                    decorator,
                    "PCF202",
                    f"`@{name}` is the Pydantic v1 decorator",
                    f"@{replacement} (mode='before'/'after'); see the python-pydantic skill",
                )


class PydanticV1MethodRule(FactsRule):
    """PCF203: v1 methods are deprecated aliases or gone."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``Model.parse_obj(...)``, ``model.dict()``, ``parse_obj_as(...)``..."""
        if not self.facts.uses("pydantic"):
            return
        name = last_name(node.func)
        dict_call = (
            isinstance(node.func, ast.Attribute)
            and name == "dict"
            and not node.args
            and set(keywords(node)) <= DICT_KEYWORDS
        )
        v1_attr = isinstance(node.func, ast.Attribute) and name in PYDANTIC_V1_METHODS
        if v1_attr or dict_call or name == "parse_obj_as":
            ctx.report(
                node,
                "PCF203",
                f"`{name}(...)` is a Pydantic v1 API",
                "model_validate / model_validate_json / model_dump / model_json_schema / "
                "model_rebuild; TypeAdapter(T).validate_python for parse_obj_as",
            )


class PydanticBaseSettingsRule:
    """PCF204: ``BaseSettings`` moved to the ``pydantic-settings`` package."""

    node_types: tuple[type[ast.AST], ...] = (ast.ImportFrom,)

    def __init__(self, facts: ModuleFacts) -> None:  # noqa: ARG002 - uniform constructor
        """Needs no facts: the import itself is the evidence."""

    def check(self, node: ast.ImportFrom, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``from pydantic import BaseSettings``."""
        if node.module == "pydantic" and any(alias.name == "BaseSettings" for alias in node.names):
            ctx.report(
                node,
                "PCF204",
                "`BaseSettings` is not in pydantic v2",
                "from pydantic_settings import BaseSettings, SettingsConfigDict",
            )


class PydanticV1ConfigKeyRule(FactsRule):
    """PCF205: v1 config keys are renamed (and silently ignored by some versions)."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call, ast.ClassDef)

    def check(self, node: ast.Call | ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag v1 keys in ``ConfigDict(...)`` or in an inner ``class Config``."""
        if not self.facts.uses("pydantic", "pydantic_settings"):
            return
        if isinstance(node, ast.Call):
            if last_name(node.func) in {"ConfigDict", "SettingsConfigDict"}:
                for key in set(keywords(node)) & PYDANTIC_V1_CONFIG:
                    self._report(node, key, ctx)
            return
        if node.name == "Config":
            for name, _annotation, stmt in class_assignments(node):
                if name in PYDANTIC_V1_CONFIG:
                    self._report(stmt, name, ctx)

    @staticmethod
    def _report(node: ast.AST, key: str, ctx: ModuleContext) -> None:
        ctx.report(
            node,
            "PCF205",
            f"`{key}` is a Pydantic v1 config key",
            "v2 names: orm_mode->from_attributes, allow_population_by_field_name->"
            "validate_by_name, allow_mutation=False->frozen=True, anystr_*->str_*",
        )


# ------------------------------------------------------------------ LangChain / LangGraph


class RemovedLangChainRule:
    """PCF301: these APIs left LangChain 1.x (they live on only in langchain-classic)."""

    node_types: tuple[type[ast.AST], ...] = (ast.ImportFrom, ast.Import)

    def __init__(self, facts: ModuleFacts) -> None:  # noqa: ARG002 - uniform constructor
        """Needs no facts: the import itself is the evidence."""

    def check(self, node: ast.ImportFrom | ast.Import, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag imports of removed modules and names."""
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
            names: list[str] = []
        else:
            modules = [node.module or ""]
            names = [alias.name for alias in node.names]
        removed_module = next((m for m in modules if is_removed_langchain_module(m)), None)
        removed_names = (
            sorted(set(names) & REMOVED_LANGCHAIN_NAMES)
            if any(m.startswith("langchain") for m in modules)
            else []
        )
        if removed_module or removed_names:
            what = removed_module or ", ".join(removed_names)
            ctx.report(
                node,
                "PCF301",
                f"`{what}` is a removed LangChain 0.x API",
                "langchain.agents.create_agent for agents, prompt | model | parser for chains, "
                "a checkpointer for memory, provider packages for models",
            )


def is_removed_langchain_module(module: str) -> bool:
    """``langchain.chains.x`` and ``langchain_classic`` count; ``langchain.agents`` does not."""
    return any(module == m or module.startswith(f"{m}.") for m in REMOVED_LANGCHAIN_MODULES)


class CreateReactAgentRule(FactsRule):
    """PCF302: ``create_react_agent`` moved to ``langchain.agents.create_agent``."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag calls of ``create_react_agent`` imported from LangGraph."""
        if last_name(node.func) != "create_react_agent":
            return
        origin = self.facts.imported.get(dotted_name(node.func).split(".")[0], "")
        if origin.startswith("langgraph") or self.facts.uses("langgraph.prebuilt"):
            ctx.report(
                node,
                "PCF302",
                "`create_react_agent` is deprecated in LangGraph 1.x",
                "from langchain.agents import create_agent (middleware for retries, limits, "
                "human approval)",
            )


class RetryMiddlewareFailureRule(FactsRule):
    """PCF303: the default ``on_failure="continue"`` turns errors into chat messages."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``ModelRetryMiddleware(...)`` without ``on_failure``."""
        if last_name(node.func) != "ModelRetryMiddleware":
            return
        given = keywords(node)
        if "on_failure" not in given and "**" not in given:
            ctx.report(
                node,
                "PCF303",
                "`ModelRetryMiddleware` without on_failure hides the final error in the chat",
                'pass on_failure="error" so the adapter can raise and the use case can fall back',
            )


class AgentCallLimitRule(FactsRule):
    """PCF304: an agent without a model-call cap can loop and bill without bound."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``create_agent(...)`` when no ``ModelCallLimitMiddleware`` can be in play."""
        if last_name(node.func) != "create_agent" or not self.facts.uses("langchain"):
            return
        if "ModelCallLimitMiddleware" in self.facts.names:
            return
        middleware = keywords(node).get("middleware")
        if middleware is None or isinstance(middleware, ast.List | ast.Tuple):
            ctx.report(
                node,
                "PCF304",
                "`create_agent` has no ModelCallLimitMiddleware",
                'add ModelCallLimitMiddleware(run_limit=..., exit_behavior="error") (and '
                "ToolCallLimitMiddleware for expensive tools)",
            )


class InterruptCheckpointerRule(FactsRule):
    """PCF305: ``interrupt()`` can only pause a graph that has a checkpointer."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``graph.compile()`` without ``checkpointer`` in modules that use ``interrupt``."""
        uses_interrupt = self.facts.imported.get("interrupt", "").startswith("langgraph")
        if (
            not uses_interrupt
            or not isinstance(node.func, ast.Attribute)
            or node.func.attr != "compile"
        ):
            return
        if dotted_name(node.func.value) == "re":
            return
        given = keywords(node)
        if "checkpointer" not in given and "**" not in given and not node.args:
            ctx.report(
                node,
                "PCF305",
                "graph uses interrupt() but is compiled without a checkpointer",
                "compile(checkpointer=...) (InMemorySaver in tests, a durable saver in "
                "production) and run with a thread_id",
            )


# ------------------------------------------------------------------ Google ADK


class AdkOutputKeyRule(FactsRule):
    """PCF401: without ``output_key`` the validated output is not kept in session state."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``LlmAgent(output_schema=...)`` without ``output_key``."""
        if not self.facts.uses("google.adk") or last_name(node.func) not in {"LlmAgent", "Agent"}:
            return
        given = keywords(node)
        if "output_schema" in given and "output_key" not in given and "**" not in given:
            ctx.report(
                node,
                "PCF401",
                "ADK agent has output_schema but no output_key",
                "add output_key=... and read session.state[output_key] after the run (not the "
                "first final event)",
            )


class AdkInMemoryRule(FactsRule):
    """PCF402: in-memory runners and sessions lose every conversation on restart."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``InMemoryRunner``; ``InMemorySessionService`` outside composition roots."""
        if not self.facts.uses("google.adk"):
            return
        name = last_name(node.func)
        if name == "InMemoryRunner" or (
            name == "InMemorySessionService" and not ctx.is_composition_root
        ):
            ctx.report(
                node,
                "PCF402",
                f"`{name}` keeps sessions in process memory",
                "build Runner(session_service=...) in the composition root from settings: "
                "DatabaseSessionService / VertexAiSessionService in production",
            )


class AdkWorkflowAgentRule(FactsRule):
    """PCF403: ADK 2.x deprecates the workflow agents in favour of ``Workflow``."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``SequentialAgent`` / ``ParallelAgent`` / ``LoopAgent``."""
        name = last_name(node.func)
        if name in ADK_WORKFLOW_AGENTS and self.facts.uses("google.adk"):
            ctx.report(
                node,
                "PCF403",
                f"`{name}` is deprecated in ADK 2.x",
                "Workflow(name=..., edges=[(START, a, b)]); routes with a dict, fan-out with a "
                "tuple and JoinNode",
            )


# ------------------------------------------------------------------ asyncio


def qualified(node: ast.AST, facts: ModuleFacts) -> str:
    """Resolve a call target through the imports: ``sleep`` -> ``time.sleep``."""
    name = dotted_name(node)
    head, _, rest = name.partition(".")
    origin = facts.imported.get(head)
    if origin is None:
        return name
    return f"{origin}.{rest}" if rest else origin


def own_nodes(function: ast.AsyncFunctionDef) -> Iterable[ast.AST]:
    """Nodes in ``function``'s body, not in nested functions, lambdas or classes."""
    nested = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef
    stack: list[ast.AST] = [node for node in function.body if not isinstance(node, nested)]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(child for child in ast.iter_child_nodes(node) if not isinstance(child, nested))


def blocking_alternative(name: str) -> str | None:
    """What to use instead of a blocking call, or ``None`` when ``name`` does not block."""
    if name in BLOCKING_CALLS:
        return BLOCKING_CALLS[name]
    package, _, function = name.rpartition(".")
    if package == "requests" and function in REQUESTS_METHODS:
        return "httpx.AsyncClient (await client.get(...)), shared and closed on shutdown"
    if package == "httpx" and function in HTTPX_SYNC_FUNCTIONS:
        return "await client.get(...) on a shared httpx.AsyncClient"
    return None


class BlockingCallInAsyncRule(FactsRule):
    """PCF501: one blocking call in a coroutine stalls every request on the event loop."""

    node_types: tuple[type[ast.AST], ...] = (ast.AsyncFunctionDef,)

    def check(self, node: ast.AsyncFunctionDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag known blocking calls made directly in the coroutine body."""
        for inner in own_nodes(node):
            if not isinstance(inner, ast.Call):
                continue
            name = qualified(inner.func, self.facts)
            alternative = blocking_alternative(name)
            if alternative:
                ctx.report(
                    inner,
                    "PCF501",
                    f"`{name}()` blocks the event loop inside `async def {node.name}`",
                    f"{alternative}; for unavoidable blocking work use "
                    "`await asyncio.to_thread(func, ...)`",
                )


class DroppedTaskRule(FactsRule):
    """PCF502: the loop keeps only a weak reference, so an unreferenced task can be collected."""

    node_types: tuple[type[ast.AST], ...] = (ast.Expr,)

    def check(self, node: ast.Expr, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``asyncio.create_task(...)`` / ``ensure_future(...)`` used as a statement."""
        call = node.value
        if not isinstance(call, ast.Call):
            return
        name = qualified(call.func, self.facts)
        receiver = dotted_name(call.func).rpartition(".")[0].lower()
        dropped = name in {"asyncio.create_task", "asyncio.ensure_future"} or (
            name.endswith(".create_task") and "loop" in receiver
        )
        if dropped:
            ctx.report(
                node,
                "PCF502",
                "the task returned by `create_task` is not kept; it can be garbage-collected "
                "mid-run and its exception is lost",
                "run it in `async with asyncio.TaskGroup() as tg: tg.create_task(...)`, or keep "
                "it in a set and discard it in `task.add_done_callback(tasks.discard)`",
            )


def catches_cancellation(handler: ast.ExceptHandler, facts: ModuleFacts) -> bool:
    """True when the handler names ``CancelledError`` (alone or in a tuple)."""
    if handler.type is None:
        return False
    types = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(qualified(kind, facts).endswith("CancelledError") for kind in types)


class SwallowedCancelRule(FactsRule):
    """PCF503: swallowing cancellation makes timeouts, TaskGroups and shutdown hang."""

    node_types: tuple[type[ast.AST], ...] = (ast.ExceptHandler,)

    def check(self, node: ast.ExceptHandler, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``except CancelledError`` blocks that never re-raise."""
        if not catches_cancellation(node, self.facts):
            return
        if any(isinstance(inner, ast.Raise) for inner in ast.walk(ast.Module(node.body, []))):
            return
        ctx.report(
            node,
            "PCF503",
            "`CancelledError` is caught and not re-raised",
            "clean up, then `raise` (bare); put cleanup in `finally` when it must always run",
        )


class GetEventLoopRule(FactsRule):
    """PCF504: ``get_event_loop()`` is deprecated outside a running loop."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``asyncio.get_event_loop()``."""
        if qualified(node.func, self.facts) == "asyncio.get_event_loop":
            ctx.report(
                node,
                "PCF504",
                "`asyncio.get_event_loop()` is deprecated and may create a stray loop",
                "`asyncio.run(main())` at the entry point; `asyncio.get_running_loop()` "
                "inside coroutines",
            )


class RequestsTimeoutRule(FactsRule):
    """PCF505: ``requests`` has no default timeout, so a stuck server hangs the worker."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``requests.get(...)`` and friends called without ``timeout=``."""
        package, _, function = qualified(node.func, self.facts).rpartition(".")
        if package != "requests" or function not in REQUESTS_METHODS:
            return
        if not {"timeout", "**"} & keywords(node).keys():
            ctx.report(
                node,
                "PCF505",
                f"`requests.{function}()` without `timeout=` can wait forever",
                "pass `timeout=(connect, read)` from settings, e.g. `timeout=(3.05, 10)`",
            )


# Registry: the single list of active rules. Each is built with the module's facts.
RULES: tuple[Callable[[ModuleFacts], Rule], ...] = (
    LegacyColumnRule,
    SessionQueryRule,
    DeclarativeBaseRule,
    CreateAllRule,
    FloatMoneyRule,
    NaiveDateTimeRule,
    DynamicRelationshipRule,
    PydanticConfigClassRule,
    PydanticValidatorRule,
    PydanticV1MethodRule,
    PydanticBaseSettingsRule,
    PydanticV1ConfigKeyRule,
    RemovedLangChainRule,
    CreateReactAgentRule,
    RetryMiddlewareFailureRule,
    AgentCallLimitRule,
    InterruptCheckpointerRule,
    AdkOutputKeyRule,
    AdkInMemoryRule,
    AdkWorkflowAgentRule,
    BlockingCallInAsyncRule,
    DroppedTaskRule,
    SwallowedCancelRule,
    GetEventLoopRule,
    RequestsTimeoutRule,
)


def load_framework_config(start: Path) -> DesignConfig:
    """Read ``[tool.pycraft.frameworks]`` (``disable``, ``exclude_dirs``, ``composition_roots``)."""
    return load_config(start, SECTION)


def check_source(source: str, path: Path, config: DesignConfig | None = None) -> list[Finding]:
    """Analyse one module's source text."""
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return []
    facts = ModuleFacts.from_tree(tree)
    ctx = ModuleContext(path, source, config or DesignConfig(), ignore_marker=SECTION)
    RuleWalker(rule(facts) for rule in RULES).walk(tree, ctx)
    return sorted(ctx.findings)


def check_paths(paths: Iterable[Path], config: DesignConfig | None = None) -> list[Finding]:
    """Analyse files and directories (tests and migrations are excluded by default)."""
    paths = list(paths)
    resolved = config or load_framework_config(paths[0] if paths else Path.cwd())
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
    parser = argparse.ArgumentParser(
        description="Check SQLAlchemy, Pydantic, LangChain, LangGraph, ADK and asyncio usage."
    )
    parser.add_argument("paths", nargs="*", type=Path, default=[Path()])
    parser.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args(argv)
    findings = check_paths(args.paths)
    for finding in findings:
        print(finding.as_github() if args.format == "github" else finding.as_text())
    if findings:
        print(
            f"\n{len(findings)} framework issue(s). See the python-sqlalchemy, python-pydantic, "
            "python-langchain-langgraph, python-google-adk and python-async skills.",
            file=sys.stderr,
        )
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
