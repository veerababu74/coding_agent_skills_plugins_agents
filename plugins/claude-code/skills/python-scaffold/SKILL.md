---
name: python-scaffold
description: Scaffold a new production-ready Python project or module with src layout, layered architecture (domain/application/infrastructure/interfaces), composition root, typed settings, uv, ruff, mypy strict, pytest, pre-commit and CI. Use when the user wants to start a new Python project, service, library, CLI or package, or add a new bounded feature module to one.
---

# Scaffold a Production Python Project

The template lives in `assets/project-template/`. Every file ends in `.tmpl`
so linters and type checkers in the host project ignore it. Placeholders:
`{{project_name}}` (kebab-case, e.g. `order-service`),
`{{package_name}}` (snake_case, e.g. `order_service`),
`{{description}}` (one sentence).

## Steps

1. Ask only for what you can't infer: project name, one-line purpose,
   type (service / library / CLI). Default to Python 3.12+.
2. Copy the template, strip `.tmpl`, rename the package and substitute
   placeholders:
   ```bash
   cp -R <skill-dir>/assets/project-template <target>
   cd <target>
   find . -name '*.tmpl' -exec sh -c 'mv "$1" "${1%.tmpl}"' _ {} \;
   mv src/__package_name__ src/<package_name>
   grep -rl '{{' . | xargs sed -i \
     -e 's/{{project_name}}/<project-name>/g' \
     -e 's/{{package_name}}/<package_name>/g' \
     -e 's/{{description}}/<description, one sentence ending in a period>/g'
   grep -rn '{{' . && echo "placeholders left!"   # must print nothing
   ```
   (On macOS use `sed -i ''`.)
3. Remove layers the project genuinely doesn't need (a small library may
   only need `domain/`), but keep the dependency direction.
4. Initialise: `git init`, `uv lock --upgrade && uv sync`, `uv run pre-commit install`.
   The template's version floors age; refresh them: `uv run python
   tools/dependency_check.py` and raise any PCV102 floors it reports
   (python-dependencies skill), plus `uv run pre-commit autoupdate`.
5. Document it: `make docs-outline` creates `docs/modules/<package>.md` for
   each package and `docs/architecture.md`; write their overview, flow and
   scenario diagrams and examples (python-module-docs skill).
6. Verify the project is green:
   `make check` (ruff, mypy, import-linter, design, security, ai, docs, pytest) and `make audit`.
7. Tell the user the layout, where to add their first feature, and the
   commands (`make check`, `make test`).

## What the template already includes
- `logging_config.py`: structured JSON/console logging, `log_context`,
  secret redaction (see the `python-logging` skill), with tests.
- `config.py`: typed settings (`APP_ENV`, `APP_LOG_LEVEL`, `APP_LOG_JSON`,
  `APP_SERVICE_NAME`).
- `bootstrap.py`: composition root that configures logging.

## REST API services
For an HTTP service, add `interfaces/api/` (FastAPI), `interfaces/http/`
(Flask), or a Django project, following the `python-rest-api` skill and its
framework reference. Add the framework to `[project].dependencies`, an entry
point script, and API tests under `tests/api/`. The kit's
`examples/order-pricing` shows a complete FastAPI interface built on this
template.

## Adding a feature module to an existing project
Create `src/<pkg>/<feature>/{domain,application,infrastructure}/` mirroring
the existing structure, define the feature's ports in
`<feature>/domain/ports.py`, and wire the concretes in `bootstrap.py`.
Follow the `python-production-code` skill for the code itself, and document
each new package (`make docs-outline`, python-module-docs skill).
