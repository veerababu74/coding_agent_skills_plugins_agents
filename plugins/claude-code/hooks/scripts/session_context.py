#!/usr/bin/env python3
"""Session-start hook: tell the agent what kind of Python project this is.

Detects frameworks and tooling from ``pyproject.toml``/requirements and prints a
short profile plus the skills and references to use. Claude Code (and Codex)
add a SessionStart hook's stdout to the agent's context.

Events: Claude Code/Codex ``SessionStart``.
"""

# stdout is this hook's output channel.
# ruff: noqa: T201, RUF100

import re
import tomllib
from pathlib import Path

from _hooklib import add_context, allow, craft_mode, read_event

FRAMEWORK_HINTS: dict[str, str] = {
    "fastapi": (
        "FastAPI: load the python-rest-api skill before adding or changing any endpoint. "
        "Create = 201 + Location header; domain errors -> application/problem+json in one "
        "exception handler; services injected with Annotated[..., Depends()]; TestClient "
        "tests for the success response and every error"
    ),
    "flask": (
        "Flask: load the python-rest-api skill (references/flask.md) before adding or "
        "changing any route; 201 + Location on create, problem+json errors, test-client tests"
    ),
    "django": (
        "Django: load the python-rest-api skill (references/django.md) before adding or "
        "changing any view or serializer; thin views over services, test-client tests"
    ),
    "djangorestframework": "Django REST Framework -> python-rest-api skill, references/django.md",
    "sqlalchemy": (
        "SQLAlchemy -> python-sqlalchemy skill (typed models, repositories, Alembic); "
        "data-architect agent"
    ),
    "alembic": "Alembic -> python-sqlalchemy skill, migration recipes and drift check",
    "celery": "Celery -> bind task ids with log_context (python-logging skill)",
    "pydantic": "Pydantic -> python-pydantic skill: v2 schemas at the edges, not domain models",
    "langchain": "LangChain -> python-langchain-langgraph skill (create_agent + middleware)",
    "langgraph": "LangGraph -> python-langchain-langgraph skill (state, retries, interrupts)",
    "google-adk": "Google ADK -> python-google-adk skill (output_key, Workflow, sessions)",
    "httpx": "httpx -> python-async skill (shared AsyncClient, timeouts, bounded fan-out)",
    "aiohttp": "aiohttp -> python-async skill (TaskGroup, timeouts, cancellation)",
    "asyncpg": "asyncpg -> python-async + python-sqlalchemy skills (AsyncSession per task)",
    "anyio": "anyio -> python-async skill (structured concurrency, cancellation)",
}
AI_LIBRARIES = (
    "anthropic", "openai", "langchain", "langchain-core", "langgraph", "llama-index",
    "llama-index-core", "pydantic-ai", "dspy", "litellm", "haystack-ai", "crewai",
    "autogen-agentchat", "semantic-kernel", "instructor", "google-adk", "sentence-transformers",
    "chromadb", "qdrant-client", "pgvector", "pinecone", "weaviate-client",
)  # fmt: skip
AI_HINT = (
    "AI/LLM code ({libraries}) -> python-llm-apps skill (+ python-rag, python-ai-agents, "
    "python-ai-observability, python-ai-evals, python-prompt-design); ai-architect / "
    "eval-engineer / prompt-engineer agents; "
    "ai_check runs after each edit (PCA codes), framework_check too (PCF codes)"
)
HOOKS_DIR = Path(__file__).resolve().parent
TOOLS = ("ruff", "mypy", "pytest", "import-linter", "pre-commit")


def dependency_names(project: Path) -> set[str]:
    """Lower-cased distribution names from pyproject.toml and requirements*.txt."""
    specs: list[str] = []
    pyproject = project / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            data = {}
        project_table = data.get("project", {})
        specs += project_table.get("dependencies", [])
        for group in (
            data.get("dependency-groups", {}) | project_table.get("optional-dependencies", {})
        ).values():
            specs += [s for s in group if isinstance(s, str)]
        specs += list(data.get("tool", {}).get("poetry", {}).get("dependencies", {}))
    for requirements in project.glob("requirements*.txt"):
        specs += requirements.read_text(encoding="utf-8", errors="ignore").splitlines()
    return {m.group(0).lower() for s in specs if (m := re.match(r"[A-Za-z0-9_.\-]+", s.strip()))}


def main() -> None:
    """Print the project profile for the agent."""
    event = read_event()
    names = dependency_names(event.cwd)
    if not names and not (event.cwd / "pyproject.toml").is_file():
        allow()  # not a Python project
    frameworks = [hint for name, hint in FRAMEWORK_HINTS.items() if name in names]
    if ai := [name for name in AI_LIBRARIES if name in names]:
        frameworks.append(AI_HINT.format(libraries=", ".join(ai)))
    tools = [tool for tool in TOOLS if tool in names]
    layout = "src/ layout" if (event.cwd / "src").is_dir() else "flat layout"
    package_manager = "uv" if (event.cwd / "uv.lock").exists() else "pip/other"
    tooling = ", ".join(tools) or "none configured (suggest the python-scaffold setup)"
    lines = [
        "Python project profile (from python-craft session hook):",
        f"- python-craft mode: {craft_mode(event.cwd)} "
        "(switch with /python-craft:mode off|lite|full)",
        f"- Layout: {layout}; package manager: {package_manager}",
        f"- Quality tools: {tooling}",
        *(f"- {hint}" for hint in frameworks),
        (
            "- Follow AGENTS.md. Skills: python-production-code, python-rest-api, python-logging, "
            "python-docs-comments, python-testing, python-security, python-dependencies, "
            "python-code-review, python-refactor, python-fix, python-scaffold, "
            "python-llm-apps, python-rag, python-ai-agents, python-ai-observability, "
            "python-ai-evals, python-prompt-design, python-module-docs, python-sqlalchemy, "
            "python-pydantic, python-langchain-langgraph, python-google-adk, python-async."
        ),
        (
            "- New or changed code ships with tests in the same change, even when not asked: "
            "tests/test_<module>.py covering success and failure paths (python-testing skill)."
        ),
        (
            "- Document every package you add or change: "
            f"`python3 {HOOKS_DIR}/module_docs.py outline` creates the page and its generated "
            "reference; write the overview, flow diagrams per scenario and examples "
            "(python-module-docs skill). The stop hook checks them (PDC codes)."
        ),
        (
            "- Never write a library version from memory: before adding or upgrading one run "
            f"`python3 {HOOKS_DIR}/dependency_check.py --latest <package>` "
            "(or `uv add <package>`, which resolves the latest)."
        ),
        f"- To assess or fix existing code: `python3 {HOOKS_DIR}/quality_report.py` "
        "(python-fix skill).",
    ]
    add_context(event, "\n".join(lines))


if __name__ == "__main__":
    main()
