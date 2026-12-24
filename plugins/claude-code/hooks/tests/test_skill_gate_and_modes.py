import json
from pathlib import Path

import pytest
from _hooklib import craft_mode
from conftest import run_hook
from skill_gate import FALLBACK, suggest

SQL_INJECTION = "def find(cursor, name):\n    cursor.execute(f\"SELECT 1 WHERE n = '{name}'\")\n"
USER_TURN = {"type": "user", "message": {"role": "user", "content": "add an endpoint"}}


def tool_use(name: str, tool_input: dict[str, object]) -> dict[str, object]:
    content = [{"type": "tool_use", "id": "t1", "name": name, "input": tool_input}]
    return {"type": "assistant", "message": {"role": "assistant", "content": content}}


def write_transcript(tmp_path: Path, *entries: dict[str, object]) -> Path:
    path = tmp_path / "transcript.jsonl"
    path.write_text("\n".join(json.dumps(entry) for entry in (USER_TURN, *entries)) + "\n")
    return path


def edit_event(target: Path, transcript: Path | None, code: str = "x = 1\n") -> dict[str, object]:
    event: dict[str, object] = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": str(target), "content": code},
        "cwd": str(target.parent),
    }
    if transcript is not None:
        event["transcript_path"] = str(transcript)
    return event


# ------------------------------------------------------------------ skill gate


def test_first_python_edit_without_a_skill_is_blocked_with_a_suggestion(tmp_path: Path) -> None:
    target = tmp_path / "api" / "products.py"

    result = run_hook("skill_gate.py", edit_event(target, write_transcript(tmp_path)))

    assert result.code == 2
    assert "python-craft:python-rest-api" in result.stderr
    assert "products.py" in result.stderr


@pytest.mark.parametrize(
    "entry",
    [
        tool_use("Skill", {"skill": "python-craft:python-rest-api"}),
        tool_use("Skill", {"skill": "python-testing"}),
        {
            "type": "user",
            "message": {"content": "<command-name>/python-craft:python-fix</command-name>"},
        },
    ],
)
def test_edit_is_allowed_once_a_python_craft_skill_was_loaded(
    tmp_path: Path, entry: dict[str, object]
) -> None:
    result = run_hook(
        "skill_gate.py", edit_event(tmp_path / "app.py", write_transcript(tmp_path, entry))
    )

    assert result.code == 0


def test_other_skills_do_not_count(tmp_path: Path) -> None:
    transcript = write_transcript(tmp_path, tool_use("Skill", {"skill": "frontend-design"}))

    assert run_hook("skill_gate.py", edit_event(tmp_path / "app.py", transcript)).code == 2


@pytest.mark.parametrize("name", ["README.md", "pyproject.toml", "app.js"])
def test_non_python_files_are_never_blocked(tmp_path: Path, name: str) -> None:
    result = run_hook("skill_gate.py", edit_event(tmp_path / name, write_transcript(tmp_path)))

    assert result.code == 0


def test_fails_open_without_a_usable_transcript(tmp_path: Path) -> None:
    other = tmp_path / "other.jsonl"
    other.write_text('{"event": "tool", "payload": {}}\n')

    for transcript in (None, tmp_path / "missing.jsonl", other):
        assert run_hook("skill_gate.py", edit_event(tmp_path / "app.py", transcript)).code == 0


def test_stops_blocking_after_three_refusals(tmp_path: Path) -> None:
    refusal: dict[str, object] = {
        "type": "user",
        "message": {"content": "[python-craft skill check] No skill"},
    }
    transcript = write_transcript(tmp_path, refusal, refusal, refusal)

    assert run_hook("skill_gate.py", edit_event(tmp_path / "app.py", transcript)).code == 0


@pytest.mark.parametrize(
    "env", [{"PYCRAFT_SKILL_GATE": "off"}, {"PYCRAFT_MODE": "lite"}, {"PYCRAFT_MODE": "off"}]
)
def test_switches_turn_the_gate_off(tmp_path: Path, env: dict[str, str]) -> None:
    result = run_hook(
        "skill_gate.py", edit_event(tmp_path / "app.py", write_transcript(tmp_path)), env=env
    )

    assert result.code == 0


def test_other_tools_are_not_gated(tmp_path: Path) -> None:
    event = edit_event(tmp_path / "app.py", write_transcript(tmp_path))

    assert run_hook("skill_gate.py", event, dialect="copilot").code == 0
    assert run_hook("skill_gate.py", event, dialect="cursor").code == 0


@pytest.mark.parametrize(
    ("path", "code", "skill"),
    [
        ("tests/test_orders.py", "", "python-testing"),
        ("src/shop/api/orders.py", "", "python-rest-api"),
        ("src/shop/handlers.py", "router = APIRouter()\n@router.post('/x')", "python-rest-api"),
        ("src/shop/models.py", "", "python-sqlalchemy"),
        ("src/shop/schemas.py", "", "python-pydantic"),
        (
            "src/shop/graph.py",
            "from langgraph.graph import StateGraph",
            "python-langchain-langgraph",
        ),
        ("src/shop/auth/tokens.py", "", "python-security"),
        ("src/shop/fetch.py", "async def fetch(): ...", "python-async"),
        ("src/shop/llm.py", "import anthropic", "python-llm-apps"),
        ("src/shop/pricing.py", "def price(): ...", FALLBACK),
    ],
)
def test_suggests_the_skill_that_fits(path: str, code: str, skill: str) -> None:
    assert suggest(Path(path), code) == skill


# ------------------------------------------------------------------ modes


def post_edit(target: Path) -> dict[str, object]:
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": str(target)},
        "cwd": str(target.parent),
    }


@pytest.mark.parametrize(("mode", "code"), [("off", 0), ("lite", 2), ("full", 2)])
def test_security_check_runs_in_lite_and_full(tmp_path: Path, mode: str, code: int) -> None:
    source = tmp_path / "repo.py"
    source.write_text(SQL_INJECTION)

    assert run_hook("security_gate.py", post_edit(source), env={"PYCRAFT_MODE": mode}).code == code


def test_safety_guards_run_even_when_off() -> None:
    event: dict[str, object] = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "rm -rf /"},
    }

    assert run_hook("guard_bash.py", event, env={"PYCRAFT_MODE": "off"}).code == 2


def test_project_mode_file_wins_over_the_user_file(tmp_path: Path) -> None:
    home, project = tmp_path / "home", tmp_path / "project"
    for base, mode in ((home, "off"), (project, "lite")):
        (base / ".claude").mkdir(parents=True)
        (base / ".claude" / "python-craft.json").write_text(json.dumps({"mode": mode}))
    source = project / "repo.py"
    source.write_text(SQL_INJECTION)
    env = {"PYCRAFT_MODE": "", "HOME": str(home)}

    assert run_hook("security_gate.py", post_edit(source), env=env).code == 2  # lite: still runs
    (project / ".claude" / "python-craft.json").unlink()
    assert run_hook("security_gate.py", post_edit(source), env=env).code == 0  # user file: off


def test_session_hint_shows_the_mode(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\ndependencies = ["fastapi"]\n')
    event: dict[str, object] = {"hook_event_name": "SessionStart", "cwd": str(tmp_path)}

    assert (
        "python-craft mode: lite"
        in run_hook("session_context.py", event, env={"PYCRAFT_MODE": "lite"}).stdout
    )
    assert run_hook("session_context.py", event, env={"PYCRAFT_MODE": "off"}).stdout == ""


def test_unknown_or_broken_settings_mean_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYCRAFT_MODE", "turbo")
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "python-craft.json").write_text("{not json")

    assert craft_mode(tmp_path) == "full"


# ------------------------------------------------------------------ panel status file


def test_hook_answers_are_recorded_for_the_panel(tmp_path: Path) -> None:
    home = tmp_path / "home"
    source = tmp_path / "repo.py"
    source.write_text(SQL_INJECTION)
    event = {**post_edit(source), "session_id": "abc-123"}

    run_hook("security_gate.py", event, env={"HOME": str(home)})
    run_hook("security_gate.py", event, env={"HOME": str(home)})

    status = json.loads((home / ".claude/python-craft/sessions/abc-123.json").read_text())
    assert status["counts"] == {"security_gate": 2}
    assert status["last"]["hook"] == "security_gate"
    assert status["last"]["kind"] == "findings"


def test_unsafe_session_ids_write_nothing(tmp_path: Path) -> None:
    home = tmp_path / "home"
    source = tmp_path / "repo.py"
    source.write_text(SQL_INJECTION)
    event = {**post_edit(source), "session_id": "../../etc/x"}

    run_hook("security_gate.py", event, env={"HOME": str(home)})

    assert not (home / ".claude").exists()
