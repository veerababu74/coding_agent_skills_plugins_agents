#!/usr/bin/env bash
# Install the Python Craft Kit into a project for Claude Code, Codex and/or Cursor.
#
# Usage: ./install.sh <project-dir> [--claude] [--codex] [--cursor] [--all]
#        (no tool flag = --all). Safe to re-run: it updates the kit's own files,
#        appends to (never overwrites) your AGENTS.md / CLAUDE.md, and merges the
#        Claude Code hook into an existing .claude/settings.json.
set -euo pipefail

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_DIR="$KIT_DIR/plugins/python-craft"
SKILLS=(python-production-code python-code-review python-refactor python-scaffold)
MARKER="<!-- python-craft-kit -->"

usage() { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
log() { printf '  \033[32m✓\033[0m %s\n' "$*"; }

[[ $# -ge 1 ]] || usage
TARGET="$1"; shift
[[ -d "$TARGET" ]] || { echo "error: '$TARGET' is not a directory" >&2; exit 1; }
TARGET="$(cd "$TARGET" && pwd)"

WANT_CLAUDE=false WANT_CODEX=false WANT_CURSOR=false
for arg in "$@"; do
  case "$arg" in
    --claude) WANT_CLAUDE=true ;;
    --codex)  WANT_CODEX=true ;;
    --cursor) WANT_CURSOR=true ;;
    --all)    WANT_CLAUDE=true WANT_CODEX=true WANT_CURSOR=true ;;
    *) usage ;;
  esac
done
if ! $WANT_CLAUDE && ! $WANT_CODEX && ! $WANT_CURSOR; then
  WANT_CLAUDE=true WANT_CODEX=true WANT_CURSOR=true
fi

# Copy the skills into <dest>, replacing earlier copies of the kit's own skills only.
install_skills() {
  local dest="$1"
  mkdir -p "$dest"
  for skill in "${SKILLS[@]}"; do
    rm -rf "${dest:?}/$skill"
    cp -R "$PLUGIN_DIR/skills/$skill" "$dest/$skill"
  done
  log "skills -> ${dest#"$TARGET"/}/"
}

# Write <src> to <dest>; if <dest> exists, append <src> once (guarded by MARKER).
install_or_append() {
  local src="$1" dest="$2"
  if [[ ! -f "$dest" ]]; then
    { echo "$MARKER"; cat "$src"; } > "$dest"
    log "created ${dest#"$TARGET"/}"
  elif grep -qF "$MARKER" "$dest"; then
    log "${dest#"$TARGET"/} already contains the kit (left unchanged)"
  else
    { echo; echo "$MARKER"; cat "$src"; } >> "$dest"
    log "appended kit rules to existing ${dest#"$TARGET"/}"
  fi
}

install_claude_hook() {
  local settings="$TARGET/.claude/settings.json"
  mkdir -p "$TARGET/.claude/hooks"
  cp "$PLUGIN_DIR/hooks/scripts/python_quality_gate.py" "$TARGET/.claude/hooks/"
  python3 - "$settings" <<'PY'
import json, sys
from pathlib import Path

path = Path(sys.argv[1])
command = 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/python_quality_gate.py"'
settings = json.loads(path.read_text()) if path.exists() else {}
post = settings.setdefault("hooks", {}).setdefault("PostToolUse", [])
already = any(h.get("command") == command for entry in post for h in entry.get("hooks", []))
if not already:
    post.append({
        "matcher": "Write|Edit|MultiEdit",
        "hooks": [{"type": "command", "command": command, "timeout": 60}],
    })
    path.write_text(json.dumps(settings, indent=2) + "\n")
PY
  log "ruff quality-gate hook -> .claude/settings.json"
}

echo "Installing Python Craft Kit into $TARGET"
install_or_append "$KIT_DIR/instructions/AGENTS.md" "$TARGET/AGENTS.md"

if $WANT_CLAUDE; then
  echo "Claude Code:"
  install_skills "$TARGET/.claude/skills"
  mkdir -p "$TARGET/.claude/agents"
  cp "$PLUGIN_DIR"/agents/*.md "$TARGET/.claude/agents/"
  log "agents -> .claude/agents/ (python-architect, python-reviewer)"
  install_claude_hook
  install_or_append "$KIT_DIR/instructions/CLAUDE.md" "$TARGET/CLAUDE.md"
fi

if $WANT_CODEX; then
  echo "Codex:"
  install_skills "$TARGET/.agents/skills"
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
fi

echo "Done. Recommended next step: commit these files so the whole team gets them."
