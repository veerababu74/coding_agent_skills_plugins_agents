import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import run_hook

needs_ruff = pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff not installed")


def make_project(root: Path, test_body: str) -> Path:
    (root / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "0"\n')
    (root / "test_demo.py").write_text(f"def test_demo() -> None:\n    {test_body}\n")
    return root


@needs_ruff
def test_quality_gate_formats_and_reports_unfixable_issues(tmp_path: Path) -> None:
    target = tmp_path / "bad.py"
    target.write_text("import os\ndef f( x ):\n  return undefined_name\n")

    result = run_hook(
        "python_quality_gate.py", {"tool_input": {"file_path": str(target)}, "cwd": str(tmp_path)}
    )

    assert result.code == 2
    assert "F821" in result.stderr  # undefined name can't be auto-fixed
    assert target.read_text().startswith("def f(x):")  # formatted, unused import removed


@needs_ruff
def test_quality_gate_passes_clean_files(tmp_path: Path) -> None:
    target = tmp_path / "ok.py"
    target.write_text("VALUE = 1\n")

    result = run_hook(
        "python_quality_gate.py", {"tool_input": {"file_path": str(target)}, "cwd": str(tmp_path)}
    )

    assert result.code == 0


def test_quality_gate_ignores_non_python(tmp_path: Path) -> None:
    result = run_hook(
        "python_quality_gate.py", {"tool_input": {"file_path": str(tmp_path / "a.md")}}
    )

    assert result.code == 0


def test_stop_gate_blocks_when_tests_fail(tmp_path: Path) -> None:
    project = make_project(tmp_path, "assert 1 == 2")

    result = run_hook(
        "stop_quality_gate.py",
        {"hook_event_name": "Stop", "cwd": str(project)},
        env={"PYCRAFT_STOP_CHECKS": "pytest"},
    )

    assert result.code == 0
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    assert "pytest failed" in str(decision["reason"])


def test_stop_gate_cursor_dialect_uses_followup(tmp_path: Path) -> None:
    project = make_project(tmp_path, "assert False")

    result = run_hook(
        "stop_quality_gate.py", {"workspace_roots": [str(project)]}, dialect="cursor",
        env={"PYCRAFT_STOP_CHECKS": "pytest"},
    )  # fmt: skip

    assert "followup_message" in result.json


@pytest.mark.parametrize(
    ("event_extra", "env"),
    [
        ({"stop_hook_active": True}, {}),            # already continuing: no loops
        ({}, {"PYCRAFT_STOP_CHECKS": "off"}),         # disabled
    ],
)  # fmt: skip
def test_stop_gate_skips(
    tmp_path: Path, event_extra: dict[str, object], env: dict[str, str]
) -> None:
    project = make_project(tmp_path, "assert False")

    result = run_hook(
        "stop_quality_gate.py",
        {"cwd": str(project), **event_extra},
        env={"PYCRAFT_STOP_CHECKS": "pytest", **env},
    )

    assert (result.code, result.stdout) == (0, "")


def test_stop_gate_passes_green_project(tmp_path: Path) -> None:
    project = make_project(tmp_path, "assert True")

    result = run_hook(
        "stop_quality_gate.py", {"cwd": str(project)}, env={"PYCRAFT_STOP_CHECKS": "pytest"}
    )

    assert (result.code, result.stdout) == (0, "")


def test_stop_gate_skips_when_no_python_changes(git_repo: Path) -> None:
    project = make_project(git_repo, "assert False")
    subprocess.run(["git", "add", "."], cwd=project, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=project, check=True)

    result = run_hook(
        "stop_quality_gate.py", {"cwd": str(project)}, env={"PYCRAFT_STOP_CHECKS": "pytest"}
    )

    assert result.stdout == ""


def test_session_context_detects_framework(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "api"\nversion = "0"\ndependencies = ["fastapi>=0.115", "SQLAlchemy"]\n'
        '[dependency-groups]\ndev = ["ruff", "pytest"]\n'
    )
    (tmp_path / "src").mkdir()

    result = run_hook(
        "session_context.py", {"hook_event_name": "SessionStart", "cwd": str(tmp_path)}
    )

    assert result.code == 0
    assert "FastAPI" in result.stdout
    assert "SQLAlchemy" in result.stdout
    assert "ruff, pytest" in result.stdout
    assert "src/ layout" in result.stdout


def test_session_context_silent_outside_python_projects(tmp_path: Path) -> None:
    assert run_hook("session_context.py", {"cwd": str(tmp_path)}).stdout == ""


def test_stop_gate_design_check_only_covers_changed_files(git_repo: Path) -> None:
    project = make_project(git_repo, "assert True")
    (project / "legacy_manager.py").write_text("class LegacyManager: ...\n")
    subprocess.run(["git", "add", "."], cwd=project, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=project, check=True)
    (project / "new_code.py").write_text("class ReportHelper: ...\n")

    result = run_hook(
        "stop_quality_gate.py", {"cwd": str(project)}, env={"PYCRAFT_STOP_CHECKS": "design"}
    )

    reason = str(json.loads(result.stdout)["reason"])
    assert "ReportHelper" in reason
    assert "LegacyManager" not in reason  # untouched legacy code is not the agent's job


def test_stop_gate_ai_check_ignores_installed_tool_files(git_repo: Path) -> None:
    project = make_project(git_repo, "assert True")
    subprocess.run(["git", "add", "."], cwd=project, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=project, check=True)
    (project / ".claude" / "hooks").mkdir(parents=True)
    (project / ".claude" / "hooks" / "kit.py").write_text('MODEL = "claude-opus-5-5"\n')
    (project / "llm.py").write_text("def answer(r):\n    return r.content[0].text\n")

    result = run_hook(
        "stop_quality_gate.py", {"cwd": str(project)}, env={"PYCRAFT_STOP_CHECKS": "ai"}
    )

    reason = str(json.loads(result.stdout)["reason"])
    assert "PCA105" in reason
    assert "kit.py" not in reason


def test_session_context_points_ai_projects_to_ai_skills(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "bot"\nversion = "0"\ndependencies = ["anthropic>=2.23", "langgraph"]\n'
    )

    result = run_hook("session_context.py", {"cwd": str(tmp_path)})

    assert "AI/LLM code (anthropic, langgraph)" in result.stdout
    assert "python-llm-apps" in result.stdout


def test_stop_gate_requires_docs_for_changed_packages(git_repo: Path) -> None:
    project = make_project(git_repo, "assert True")
    subprocess.run(["git", "add", "."], cwd=project, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=project, check=True)
    package = project / "src" / "shop"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""Shop."""\n')
    (package / "cart.py").write_text('def total() -> int:\n    """Sum."""\n    return 0\n')
    env = {"PYCRAFT_STOP_CHECKS": "docs"}

    blocked = run_hook("stop_quality_gate.py", {"cwd": str(project)}, env=env)
    pyproject = project / "pyproject.toml"
    pyproject.write_text(pyproject.read_text() + "[tool.pycraft.docs]\nenabled = false\n")
    allowed = run_hook("stop_quality_gate.py", {"cwd": str(project)}, env=env)

    assert "PDC101" in str(json.loads(blocked.stdout)["reason"])
    assert allowed.stdout.strip() in {"", "{}"}
    assert allowed.code == 0


def test_session_context_asks_for_module_docs(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "d"\nversion = "0"\n')

    result = run_hook("session_context.py", {"cwd": str(tmp_path)})

    assert "module_docs.py outline" in result.stdout
    assert "python-prompt-design" in result.stdout
