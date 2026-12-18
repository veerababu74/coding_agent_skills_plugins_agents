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
     -e 's/{{description}}/<description>/g'
   grep -rn '{{' . && echo "placeholders left!"   # must print nothing
   ```
   (On macOS use `sed -i ''`.)
3. Remove layers the project genuinely doesn't need (a small library may
   only need `domain/`), but keep the dependency direction.
4. Initialise: `git init`, `uv sync`, `uv run pre-commit install`.
5. Verify the empty project is green:
   `make check` (ruff, mypy, import-linter, pytest).
6. Tell the user the layout, where to add their first feature, and the
   commands (`make check`, `make test`).

## Adding a feature module to an existing project
Create `src/<pkg>/<feature>/{domain,application,infrastructure}/` mirroring
the existing structure, define the feature's ports in
`<feature>/domain/ports.py`, and wire the concretes in `bootstrap.py`.
Follow the `python-production-code` skill for the code itself.
