---
description: Switch python-craft checks off, lite or full for this project (or all projects), or show the current mode
argument-hint: "[off|lite|full|status] [--all-projects]"
allowed-tools: Read, Write
disable-model-invocation: true
---

Set the python-craft mode from these arguments: `$ARGUMENTS`

| Mode | What runs |
|---|---|
| `off` | Only the safety guards: protected files and dangerous shell commands are still blocked. No session hints, checks, skill check or final gate. |
| `lite` | The safety guards, session hints, and ruff, security and secret checks after each edit. No design, AI, framework or dependency checks, no skill check, no final gate. |
| `full` (default) | Everything: a python-craft skill must be loaded before the first Python edit, every check runs after each edit, and the final quality gate runs before finishing. |

Steps:

1. If the arguments are empty or `status`: read `.claude/python-craft.json` in the project root, then `~/.claude/python-craft.json`, and report which mode is in effect and where it comes from (the project file wins; with neither, the mode is `full`). Mention that a `PYCRAFT_MODE` environment variable overrides both. Stop there.
2. Otherwise the first argument must be `off`, `lite` or `full`. If it isn't, show the table above and stop.
3. Write `{"mode": "<mode>"}` to `.claude/python-craft.json` in the project root, or to `~/.claude/python-craft.json` when `--all-projects` is given. Keep any other keys already in the file.
4. Reply in two or three lines: the new mode, the file it was saved in, that the hooks use it from the next tool call (session hints from the next session), and the command to switch back.
