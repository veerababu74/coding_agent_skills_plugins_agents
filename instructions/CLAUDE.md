# CLAUDE.md

@AGENTS.md

## Claude Code specifics
- For new features spanning several modules, ask the `python-architect` agent for a design
  first; after significant changes, run the `python-reviewer` agent before reporting done.
- The `python-craft` plugin auto-runs ruff after each edit; fix any issues it reports
  immediately rather than deferring them.
