# python-craft-panel

A bar above the Claude Code prompt for the
[python-craft](../claude-code) plugin, like a control panel:

- **Off / Lite / Full** buttons. The selected mode is highlighted; a press
  saves it to `.claude/python-craft.json` in the project, exactly like
  `/python-craft:mode`.
- **Where the mode comes from**: this project, all projects
  (`~/.claude/python-craft.json`), the `PYCRAFT_MODE` environment variable,
  or the default.
- **The skill loaded this session**, or "no skill yet" in full mode.
- **The last check**: which hook blocked an edit or found issues, how long
  ago, and how many times the checks spoke up this session.

Install it next to python-craft (it reads the files python-craft's hooks
write; it changes no code):

```text
/plugin install python-craft-panel@python-craft-kit
```

The bar shows in the Claude Code terminal and in the desktop, VS Code and
mobile apps. To hide it, collapse the bar or uninstall the plugin.

Development: `claude plugin validate plugins/claude-code-panel` and
`claude plugin test plugins/claude-code-panel`.
