import json
from pathlib import Path

from _hooklib import CLAUDE, CURSOR, parse_dialect, read_event


def test_parse_dialect_defaults_to_claude() -> None:
    assert parse_dialect([]) == CLAUDE
    assert parse_dialect(["--dialect", "cursor"]) == CURSOR
    assert parse_dialect(["--cursor"]) == CURSOR
    assert parse_dialect(["--dialect", "bogus"]) == CLAUDE


def test_read_event_claude_edit(tmp_path: Path) -> None:
    event = read_event(
        [],
        json.dumps(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "Edit",
                "tool_input": {"file_path": "src/app.py"},
                "cwd": str(tmp_path),
            }
        ),
    )

    assert event.event_name == "PostToolUse"
    assert event.file_paths == (tmp_path / "src/app.py",)
    assert event.python_files == event.file_paths


def test_read_event_codex_apply_patch_and_list_command(tmp_path: Path) -> None:
    patch = "*** Begin Patch\n*** Update File: a.py\n@@\n*** Add File: pkg/b.py\n+x\n*** End Patch"

    edit = read_event([], json.dumps({"tool_input": {"input": patch}, "cwd": str(tmp_path)}))
    shell = read_event([], json.dumps({"tool_input": {"command": ["git", "push", "-f"]}}))

    assert edit.file_paths == (tmp_path / "a.py", tmp_path / "pkg/b.py")
    assert edit.command == ""
    assert shell.command == "git push -f"


def test_read_event_cursor_top_level_fields(tmp_path: Path) -> None:
    event = read_event(
        ["--cursor"],
        json.dumps(
            {
                "hook_event_name": "afterFileEdit",
                "file_path": str(tmp_path / "x.py"),
                "command": "ls",
                "workspace_roots": [str(tmp_path)],
            }
        ),
    )

    assert event.dialect == CURSOR
    assert event.file_paths == (tmp_path / "x.py",)
    assert event.command == "ls"
    assert event.cwd == tmp_path


def test_read_event_tolerates_garbage() -> None:
    assert read_event([], "not json").raw == {}
    assert read_event([], "[1, 2]").raw == {}
    assert read_event([], "").file_paths == ()
