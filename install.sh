#!/usr/bin/env bash
# Install the Python Craft Kit into a project for Claude Code, Codex, Cursor and/or GitHub Copilot.
#
# Usage: ./install.sh <project-dir> [--claude] [--codex] [--cursor] [--copilot] [--all] [--no-hooks]
#        (no tool flag = --all). Safe to re-run: it updates the kit's own files,
#        appends to (never overwrites) your AGENTS.md / CLAUDE.md, and merges hooks
#        into existing settings/hooks JSON files without duplicating entries.
set -euo pipefail

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_DIR="$KIT_DIR/plugins/claude-code"
COPILOT_DIR="$KIT_DIR/plugins/github-copilot"
HOOK_SCRIPTS_DIR="$PLUGIN_DIR/hooks/scripts"
MARKER="<!-- python-craft-kit -->"

usage() { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
log() { printf '  \033[32m✓\033[0m %s\n' "$*"; }

[[ $# -ge 1 ]] || usage
TARGET="$1"; shift
[[ -d "$TARGET" ]] || { echo "error: '$TARGET' is not a directory" >&2; exit 1; }
TARGET="$(cd "$TARGET" && pwd)"

WANT_CLAUDE=false WANT_CODEX=false WANT_CURSOR=false WANT_COPILOT=false WANT_HOOKS=true
for arg in "$@"; do
  case "$arg" in
    --claude)   WANT_CLAUDE=true ;;
    --codex)    WANT_CODEX=true ;;
    --cursor)   WANT_CURSOR=true ;;
    --copilot)  WANT_COPILOT=true ;;
    --all)      WANT_CLAUDE=true WANT_CODEX=true WANT_CURSOR=true WANT_COPILOT=true ;;
    --no-hooks) WANT_HOOKS=false ;;
    *) usage ;;
  esac
done
if ! $WANT_CLAUDE && ! $WANT_CODEX && ! $WANT_CURSOR && ! $WANT_COPILOT; then
  WANT_CLAUDE=true WANT_CODEX=true WANT_CURSOR=true WANT_COPILOT=true
fi

rel() { echo "${1#"$TARGET"/}"; }

# Copy every kit skill into <dest>, replacing earlier copies of the kit's own skills only.
install_skills() {
  local dest="$1" skill
  mkdir -p "$dest"
  for skill in "$PLUGIN_DIR"/skills/*/; do
    skill="$(basename "$skill")"
    rm -rf "${dest:?}/$skill"
    cp -R "$PLUGIN_DIR/skills/$skill" "$dest/$skill"
  done
  log "skills -> $(rel "$dest")/"
}

install_agents() {
  local dest="$1"
  mkdir -p "$dest"
  cp "$PLUGIN_DIR"/agents/*.md "$dest/"
  log "agents -> $(rel "$dest")/ ($(cd "$PLUGIN_DIR/agents" && ls *.md | sed 's/\.md$//' | paste -sd, - | sed 's/,/, /g'))"
}

install_hook_scripts() {
  local dest="$1"
  mkdir -p "$dest"
  cp "$HOOK_SCRIPTS_DIR"/*.py "$dest/"
  chmod -x "$dest/_hooklib.py"  # a library module, not an entry point
}

# Write <src> to <dest>; if <dest> exists, append <src> once (guarded by MARKER).
install_or_append() {
  local src="$1" dest="$2"
  if [[ ! -f "$dest" ]]; then
    { echo "$MARKER"; cat "$src"; } > "$dest"
    log "created $(rel "$dest")"
  elif grep -qF "$MARKER" "$dest"; then
    log "$(rel "$dest") already contains the kit (left unchanged)"
  else
    { echo; echo "$MARKER"; cat "$src"; } >> "$dest"
    log "appended kit rules to existing $(rel "$dest")"
  fi
}

# Merge the "hooks" object of <source-json> into <dest-json>, skipping identical entries.
# Optional: <from> <to> rewrites script paths inside the source before merging.
merge_hooks_json() {
  python3 - "$@" <<'PY'
import json, sys
from pathlib import Path

source, dest = Path(sys.argv[1]), Path(sys.argv[2])
text = source.read_text()
if len(sys.argv) == 5:
    text = text.replace(sys.argv[3], sys.argv[4])
incoming = json.loads(text)
current = json.loads(dest.read_text()) if dest.exists() and dest.read_text().strip() else {}
for key, value in incoming.items():           # e.g. Cursor's "version"
    if key not in ("hooks", "description"):
        current.setdefault(key, value)
hooks = current.setdefault("hooks", {})
def commands(entry):
    """Commands in an entry: Claude/Codex nest them in a matcher group, Cursor doesn't."""
    return [h.get("command") for h in entry.get("hooks", [entry])]

for event, entries in incoming.get("hooks", {}).items():
    existing = hooks.setdefault(event, [])
    known = {c for e in existing for c in commands(e)}
    for entry in entries:
        if "hooks" in entry:  # matcher group: keep only hooks not installed yet (upgrades)
            fresh = [h for h in entry["hooks"] if h.get("command") not in known]
            if fresh:
                existing.append({**entry, "hooks": fresh})
        elif entry.get("command") not in known:
            existing.append(entry)
        known.update(commands(entry))
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(current, indent=2) + "\n")
PY
}

echo "Installing Python Craft Kit into $TARGET"
install_or_append "$KIT_DIR/instructions/AGENTS.md" "$TARGET/AGENTS.md"

if $WANT_CLAUDE; then
  echo "Claude Code:"
  install_skills "$TARGET/.claude/skills"
  install_agents "$TARGET/.claude/agents"
  if $WANT_HOOKS; then
    install_hook_scripts "$TARGET/.claude/hooks"
    merge_hooks_json "$PLUGIN_DIR/hooks/hooks.json" "$TARGET/.claude/settings.json" \
      '${CLAUDE_PLUGIN_ROOT}/hooks/scripts' '$CLAUDE_PROJECT_DIR/.claude/hooks'
    log "12 hooks -> .claude/hooks/ + .claude/settings.json"
    mkdir -p "$TARGET/.claude/commands"
    sed 's#/python-craft:mode#/python-craft-mode#g' "$PLUGIN_DIR/commands/mode.md" \
      > "$TARGET/.claude/commands/python-craft-mode.md"
    log "mode switch -> /python-craft-mode off|lite|full"
  fi
  install_or_append "$KIT_DIR/instructions/CLAUDE.md" "$TARGET/CLAUDE.md"
fi

if $WANT_CODEX; then
  echo "Codex:"
  install_skills "$TARGET/.agents/skills"
  if $WANT_HOOKS; then
    install_hook_scripts "$TARGET/.codex/hooks"
    merge_hooks_json "$KIT_DIR/codex/hooks.json" "$TARGET/.codex/hooks.json"
    log "hooks -> .codex/hooks/ + .codex/hooks.json (review them with /hooks in Codex)"
  fi
  log "AGENTS.md is read by Codex automatically"
fi

if $WANT_CURSOR; then
  echo "Cursor:"
  mkdir -p "$TARGET/.cursor/rules"
  cp "$KIT_DIR"/cursor/rules/*.mdc "$TARGET/.cursor/rules/"
  log "rules -> .cursor/rules/"
  if $WANT_CLAUDE || $WANT_CODEX; then
    log "skills: Cursor also reads .claude/skills and .agents/skills (no extra copy)"
  else
    install_skills "$TARGET/.cursor/skills"
  fi
  if $WANT_CLAUDE; then
    log "agents: Cursor also reads .claude/agents (no extra copy)"
  else
    install_agents "$TARGET/.cursor/agents"
  fi
  if $WANT_HOOKS; then
    install_hook_scripts "$TARGET/.cursor/hooks"
    merge_hooks_json "$KIT_DIR/cursor/hooks.json" "$TARGET/.cursor/hooks.json"
    log "hooks -> .cursor/hooks/ + .cursor/hooks.json"
  fi
fi

if $WANT_COPILOT; then
  echo "GitHub Copilot:"
  if $WANT_CLAUDE || $WANT_CODEX; then
    log "skills: Copilot also reads .claude/skills and .agents/skills (no extra copy)"
  else
    install_skills "$TARGET/.github/skills"
  fi
  mkdir -p "$TARGET/.github/agents"
  cp "$COPILOT_DIR"/agents/*.agent.md "$TARGET/.github/agents/"
  log "agents -> .github/agents/ (*.agent.md with Copilot tool names)"
  if $WANT_HOOKS; then
    install_hook_scripts "$TARGET/.github/hooks/python-craft"
    # Repository hooks run from the repository; point the commands at the copied scripts.
    python3 - "$COPILOT_DIR/hooks/hooks.json" "$TARGET/.github/hooks/python-craft.json" <<'PY'
import re, sys
from pathlib import Path
text = Path(sys.argv[1]).read_text()
text = re.sub(r'\$\{PLUGIN_ROOT:-[^"]*?python-craft\}/hooks/scripts',
              r'$(git rev-parse --show-toplevel)/.github/hooks/python-craft', text)
Path(sys.argv[2]).write_text(text)
PY
    log "hooks -> .github/hooks/python-craft/ + .github/hooks/python-craft.json"
    if $WANT_CLAUDE; then
      log "note: Copilot CLI also reads .claude/settings.json, so it runs both hook sets"
    fi
  fi
  log "AGENTS.md is read by Copilot automatically"
fi

echo "Done. Recommended next step: commit these files so the whole team gets them."
