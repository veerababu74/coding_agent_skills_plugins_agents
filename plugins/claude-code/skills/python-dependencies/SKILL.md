---
name: python-dependencies
description: Add, upgrade and audit Python dependencies using the latest stable releases verified against PyPI, never version numbers from memory. Use whenever a new framework or library is introduced, pyproject.toml or requirements files are edited, a package is upgraded or pinned, a migration to a new major version is needed, or the user asks about outdated or vulnerable packages.
---

# Current, Safe Dependencies

Your training data is months or years old. Version numbers, APIs and "best
practice" setup you remember for a library may be obsolete. **Look it up;
never write a version from memory.**

## Adding a library

1. **Is it needed?** Prefer the standard library or something already in
   the project. Each dependency is attack surface and upgrade work.
2. **Choose well-maintained packages:** recent releases, active
   maintainers, typed (`py.typed`), a permissive license compatible with the
   project. Beware typosquats: check the exact PyPI name.
3. **Get the real latest version:**
   ```bash
   python3 <hooks-dir>/dependency_check.py --latest fastapi pydantic-settings
   ```
   (`<hooks-dir>` is printed by the session-start hook; or `.claude/hooks`,
   `.codex/hooks`, `.cursor/hooks`, or the `tools/` folder of scaffolded projects.)
4. **Add it with the package manager**, which resolves the newest release:
   ```bash
   uv add fastapi                  # runtime  -> "fastapi>=<latest>"
   uv add --dev pytest-asyncio     # dev only
   ```
   Without uv: write `name>=<latest>` in `pyproject.toml` yourself, with
   the version from step 3.
5. **Learn the current API, not the remembered one.** Read the installed
   package (`python -c "import pkg, inspect; print(pkg.__version__)"`, its
   docstrings, `help()`), its changelog and migration guide. Notable cases
   where old patterns are wrong: Pydantic v1 -> v2 (`model_validate`,
   `ConfigDict`, `field_validator`), SQLAlchemy 1.x -> 2.x (`select()`,
   `Session.execute`, `Mapped[...]`), FastAPI `on_event` -> `lifespan`,
   Django settings/URL changes per major release.
6. **Prove it works:** `uv run pytest`, `uv run mypy`, then run the
   dependency check below.

## Declaring versions

| Where | Rule |
|---|---|
| Applications | `name>=X.Y` floor in `pyproject.toml` + a committed `uv.lock` for exact, reproducible installs |
| Libraries | Floors only (`>=`); no upper caps unless a known break; never `==` |
| Never | Bare names (`requests`), floors from memory, `*`, unpinned Git URLs |
| Python | `requires-python = ">=3.12"` (or the project's oldest supported) |

Keep an older floor on purpose (LTS, platform constraint) only with a
reason on the line: `"django>=5.2",  # deps: ignore[PCV102] LTS until 2028`.

## Upgrading

```bash
uv tree --outdated --depth 1            # what's behind
uv lock --upgrade-package sqlalchemy    # one package (preferred)
uv lock --upgrade                       # everything (then run all tests)
```

For each **major** upgrade: read the migration guide, run deprecation
warnings as errors (`pytest -W error::DeprecationWarning`), fix, then raise
the floor in `pyproject.toml`. One major upgrade per commit.

## Auditing

```bash
python3 <hooks-dir>/dependency_check.py   # floors behind latest + known vulns (PyPI)
uv run pip-audit --skip-editable          # vulns in the installed environment
```

| Code | Meaning | Fix |
|---|---|---|
| PCV101 | no lower bound | `uv add <pkg>` or write `>=<latest>` |
| PCV102 | floor behind latest major/minor | upgrade (read changelog), raise floor |
| PCV201 | locked/minimum version has known vulnerabilities | upgrade to the suggested version, re-lock, test |

A vulnerability with no fixed release: check whether the vulnerable code
path is used, mitigate (config, input validation), document it, and track it.

## Automate it

- The `dependency_gate` hook runs this check whenever dependency files change;
  the stop gate runs it again (plus pip-audit) before the agent finishes.
- In CI: `make audit` (pip-audit + dependency_check).
- Enable Dependabot or Renovate for `uv.lock` / `pyproject.toml` and GitHub
  Actions, so upgrades arrive as small, tested PRs.
