"""The Cursor and GitHub Copilot plugins are generated, current and well formed.

``scripts/build_plugins.py`` writes them from the Claude Code plugin. These tests
check what each tool's documentation requires and run the generated hook commands
the way each tool would.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[4]
CURSOR = KIT / "plugins" / "cursor"
COPILOT = KIT / "plugins" / "github-copilot"
KEBAB = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
COPILOT_TOOLS = {"view", "grep", "glob", "bash", "edit", "create", "web_fetch"}
COPILOT_EVENTS = {"SessionStart", "PreToolUse", "PostToolUse", "Stop"}
SCRIPT = re.compile(r"/hooks/scripts/(\w+\.py)")


def load(path: Path) -> dict[str, object]:
    data: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return data


def frontmatter(path: Path) -> dict[str, str]:
    _, header, _ = path.read_text(encoding="utf-8").split("---\n", 2)
    return {
        key.strip(): value.strip()
        for key, _, value in (line.partition(":") for line in header.splitlines())
    }


def hook_entries(hooks_file: Path) -> list[dict[str, object]]:
    hooks = load(hooks_file)["hooks"]
    assert isinstance(hooks, dict)
    return [entry for entries in hooks.values() for entry in entries]


def test_generated_plugins_are_up_to_date() -> None:
    result = subprocess.run(
        [sys.executable, str(KIT / "scripts" / "build_plugins.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize(
    ("catalog", "manifest"),
    [
        (".claude-plugin/marketplace.json", ".claude-plugin/plugin.json"),
        (".cursor-plugin/marketplace.json", ".cursor-plugin/plugin.json"),
        (".github/plugin/marketplace.json", "plugin.json"),
    ],
)
def test_each_marketplace_points_at_its_own_plugin(catalog: str, manifest: str) -> None:
    data = load(KIT / catalog)
    plugins = data["plugins"]
    assert isinstance(plugins, list)

    assert KEBAB.match(str(data["name"]))
    for entry in plugins:
        folder = KIT / entry["source"]
        assert (folder / manifest).is_file()
        assert load(folder / manifest)["name"] == entry["name"]


@pytest.mark.parametrize("plugin", [CURSOR, COPILOT])
def test_skills_have_name_matching_folder_and_description(plugin: Path) -> None:
    skills = sorted((plugin / "skills").glob("*/SKILL.md"))

    assert len(skills) >= 20
    for skill in skills:
        fields = frontmatter(skill)
        assert fields["name"] == skill.parent.name
        assert fields["description"]


def test_cursor_agents_and_rules_have_required_frontmatter() -> None:
    for agent in (CURSOR / "agents").glob("*.md"):
        assert {"name", "description"} <= frontmatter(agent).keys()
    for rule in (CURSOR / "rules").glob("*.mdc"):
        assert frontmatter(rule)["description"]


def test_copilot_agents_use_copilot_tool_names() -> None:
    agents = sorted((COPILOT / "agents").glob("*.agent.md"))

    assert agents
    for agent in agents:
        fields = frontmatter(agent)
        assert fields["name"] == agent.name.removesuffix(".agent.md")
        assert set(json.loads(fields["tools"])) <= COPILOT_TOOLS
        assert "model" not in fields


def test_copilot_manifest_uses_the_legacy_format_with_explicit_paths() -> None:
    manifest = load(COPILOT / "plugin.json")

    assert "$schema" not in manifest  # Agent Plugins 1.0 would ignore agents/ and hooks
    for field in ("agents", "skills", "hooks"):
        assert (COPILOT / str(manifest[field])).exists()


@pytest.mark.parametrize("plugin", [CURSOR, COPILOT])
def test_every_hook_runs_a_script_shipped_in_the_plugin(plugin: Path) -> None:
    hooks_file = plugin / "hooks" / "hooks.json"
    assert load(hooks_file)["version"] == 1

    for entry in hook_entries(hooks_file):
        command = str(entry.get("command") or entry["bash"])
        script = SCRIPT.search(command)
        assert script, command
        assert (plugin / "hooks" / "scripts" / script.group(1)).is_file()


def test_copilot_hooks_use_supported_events() -> None:
    hooks = load(COPILOT / "hooks" / "hooks.json")["hooks"]
    assert isinstance(hooks, dict)

    assert set(hooks) <= COPILOT_EVENTS


def run_shell(command: str, payload: dict[str, object], env: dict[str, str]) -> str:
    """Run a hook command through bash, as Cursor and Copilot do."""
    result = subprocess.run(
        ["bash", "-c", command],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **env},
        timeout=60,
    )
    return result.stdout


def protect_files_command(hooks_file: Path) -> str:
    return next(
        str(entry.get("command") or entry["bash"])
        for entry in hook_entries(hooks_file)
        if "protect_files" in str(entry.get("command") or entry["bash"])
    )


def test_copilot_hook_command_finds_scripts_through_plugin_root(tmp_path: Path) -> None:
    command = protect_files_command(COPILOT / "hooks" / "hooks.json")
    payload: dict[str, object] = {"hook_event_name": "PreToolUse", "tool_name": "Edit",
               "tool_input": {"path": str(tmp_path / ".env")}, "cwd": str(tmp_path)}  # fmt: skip

    output = run_shell(command, payload, {"PLUGIN_ROOT": str(COPILOT)})

    assert json.loads(output)["permissionDecision"] == "deny"


def test_copilot_hook_command_falls_back_to_the_install_folder(tmp_path: Path) -> None:
    installed = tmp_path / "copilot-home" / "installed-plugins" / "python-craft-kit"
    installed.mkdir(parents=True)
    (installed / "python-craft").symlink_to(COPILOT)
    command = protect_files_command(COPILOT / "hooks" / "hooks.json")
    payload: dict[str, object] = {"hook_event_name": "PreToolUse", "tool_name": "Edit",
               "tool_input": {"path": str(tmp_path / ".env")}, "cwd": str(tmp_path)}  # fmt: skip
    env = {"COPILOT_HOME": str(tmp_path / "copilot-home")}
    env_without_root = {key: value for key, value in os.environ.items() if key != "PLUGIN_ROOT"}

    result = subprocess.run(
        ["bash", "-c", command],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        env={**env_without_root, **env},
        timeout=60,
    )

    assert json.loads(result.stdout)["permissionDecision"] == "deny"


def test_cursor_hook_command_runs_from_the_plugin_root(tmp_path: Path) -> None:
    hooks = load(CURSOR / "hooks" / "hooks.json")["hooks"]
    assert isinstance(hooks, dict)
    command = str(hooks["beforeShellExecution"][0]["command"])

    output = run_shell(
        command,
        {"command": "git push --force origin main", "workspace_roots": [str(tmp_path)]},
        {"CURSOR_PLUGIN_ROOT": str(CURSOR)},
    )

    assert json.loads(output)["permission"] == "deny"
