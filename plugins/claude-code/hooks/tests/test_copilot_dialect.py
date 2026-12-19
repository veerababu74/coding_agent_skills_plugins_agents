"""GitHub Copilot answers through JSON on stdout, never through exit code 2.

Payloads follow Copilot's PascalCase (VS Code compatible) events: ``tool_name``
and ``tool_input`` with the runtime's argument names (``path``, ``command``).
"""

from pathlib import Path

from _hooklib import COPILOT, parse_dialect, read_event
from conftest import run_hook

SQL_INJECTION = "def find(cursor, name):\n    cursor.execute(f\"SELECT 1 WHERE n = '{name}'\")\n"


def copilot_tool(tool: str, path: Path) -> dict[str, object]:
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": tool,
        "tool_input": {"path": str(path)},
        "cwd": str(path.parent),
    }


def test_parse_dialect_accepts_copilot() -> None:
    assert parse_dialect(["--dialect", "copilot"]) == COPILOT


def test_read_event_copilot_ignores_paths_of_read_only_tools(tmp_path: Path) -> None:
    viewed = read_event(["--dialect", "copilot"], '{"tool_name": "view", "tool_input": '
                        f'{{"path": "{tmp_path / "a.py"}"}}}}')  # fmt: skip
    edited = read_event(["--dialect", "copilot"], '{"tool_name": "Edit", "tool_input": '
                        f'{{"path": "{tmp_path / "a.py"}"}}}}')  # fmt: skip

    assert viewed.file_paths == ()
    assert edited.python_files == (tmp_path / "a.py",)


def test_protect_files_denies_with_permission_decision(tmp_path: Path) -> None:
    event: dict[str, object] = {"hook_event_name": "PreToolUse", "tool_name": "Edit",
             "tool_input": {"path": str(tmp_path / ".env")}, "cwd": str(tmp_path)}  # fmt: skip

    result = run_hook("protect_files.py", event, dialect="copilot")

    assert result.code == 0
    assert result.json["permissionDecision"] == "deny"
    assert "Blocked edit" in str(result.json["permissionDecisionReason"])


def test_guard_bash_denies_with_permission_decision(tmp_path: Path) -> None:
    event: dict[str, object] = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "git push --force origin main"},
        "cwd": str(tmp_path),
    }

    result = run_hook("guard_bash.py", event, dialect="copilot")

    assert result.code == 0
    assert result.json["permissionDecision"] == "deny"


def test_post_edit_feedback_reaches_the_model_as_additional_context(tmp_path: Path) -> None:
    source = tmp_path / "pricing.py"
    source.write_text(SQL_INJECTION)

    result = run_hook("security_gate.py", copilot_tool("Edit", source), dialect="copilot")

    assert result.code == 0
    assert "PCS106" in str(result.json["additionalContext"])


def test_post_tool_hooks_stay_silent_after_view(tmp_path: Path) -> None:
    source = tmp_path / "pricing.py"
    source.write_text(SQL_INJECTION)

    result = run_hook("security_gate.py", copilot_tool("view", source), dialect="copilot")

    assert (result.code, result.stdout) == (0, "")


def test_session_context_returns_additional_context(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\ndependencies = ["sqlalchemy"]\n'
    )

    result = run_hook(
        "session_context.py",
        {"hook_event_name": "SessionStart", "cwd": str(tmp_path)},
        dialect="copilot",
    )

    assert "python-sqlalchemy" in str(result.json["additionalContext"])


def test_stop_gate_blocks_with_decision(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "0"\n')
    (tmp_path / "test_demo.py").write_text("def test_demo() -> None:\n    assert False\n")

    result = run_hook(
        "stop_quality_gate.py",
        {"hook_event_name": "Stop", "cwd": str(tmp_path), "stop_hook_active": False},
        dialect="copilot",
        env={"PYCRAFT_STOP_CHECKS": "pytest"},
    )

    assert result.json["decision"] == "block"
