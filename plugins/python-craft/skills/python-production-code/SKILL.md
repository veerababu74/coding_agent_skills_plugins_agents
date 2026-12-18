---
name: python-production-code
description: Write or extend production-grade Python that follows SOLID principles, fitting design patterns, strict typing and a layered architecture, so any developer can read, maintain and scale it. Use whenever creating or changing Python modules, classes, services, APIs, CLIs or libraries, even if the user only says "write a function" or "add a feature".
---

# Production-Grade Python

Goal: code a new team member understands in minutes, changes safely, and scales
without rewrites. Clarity beats cleverness. Simple beats "pattern-heavy".

## Workflow (follow in order)

1. **Understand before typing.** Read the surrounding code, the project's
   `pyproject.toml`, and existing conventions. Match what is there unless it
   breaks a rule below; if so, say so.
2. **Design every class and function before writing it.** Answer the six
   questions in `references/class-function-design.md`: one responsibility
   (one sentence, no "and"), layer, injected collaborators, the **next likely
   variant** (your extension point), the kind of class, and the name. For
   anything bigger than one function, state the design in 2-5 lines,
   including any pattern *and the problem it solves*.
3. **Write the code** using the class shapes and rules below.
4. **Write the tests** alongside (pytest, fakes over mocks).
   See `references/testing.md`.
5. **Verify.** Run what the project has, typically:
   `ruff format . && ruff check --fix . && mypy . && pytest -q`, plus the
   design checker (`python tools/design_check.py src`; in Claude Code, Codex
   and Cursor it also runs automatically after each edit). Fix every finding;
   silence one only with `# design: ignore[PCDxxx] <reason>`.
6. **Self-review** against the checklist in `class-function-design.md`
   section 6: would the next feature be an *addition* rather than an edit?
7. **Report** what you built, the design decisions, and anything left undone.

## Rules

### Structure
- `src/` layout. Layers: `domain` (pure business rules, no I/O) ->
  `application` (use cases / services) -> `infrastructure` (DB, HTTP, files)
  and `interfaces` (CLI, API). Dependencies point **inward only**.
- One responsibility per module and class. Module > ~300 lines or class > ~200
  lines is a signal to split.
- Wire dependencies in **one composition root** (`bootstrap.py` / `main.py`).
  Nowhere else instantiates infrastructure.

### SOLID in Python (details: `references/solid.md`)
- **S**: one reason to change per class/function. Functions <= ~30 lines,
  <= 5 parameters (group the rest in a dataclass), no boolean flag params.
- **O**: add behaviour by adding a class (Strategy/registry), not by growing
  `if/elif` chains on a type.
- **L**: subclasses honour the parent contract: no narrower inputs, no new
  exceptions, no `NotImplementedError` for inherited methods.
- **I**: small, role-based `Protocol`s (`OrderReader`, `OrderWriter`), not one
  fat interface.
- **D**: depend on `typing.Protocol` abstractions, inject them through
  `__init__`. Never construct DB clients, HTTP sessions or clocks inside
  business logic.

### Design patterns (catalogue: `references/design-patterns.md`)
Use a pattern only when it removes a real problem you can name. Common fits:
Strategy (swappable algorithms), Factory/Registry (choose implementation from
config), Repository + Unit of Work (persistence), Adapter (third-party APIs),
Decorator (cross-cutting: retry, caching, timing), Observer/domain events
(decoupled side effects), Builder (complex construction). Prefer composition
over inheritance; avoid Singletons (inject one shared instance instead).

### Readability
- Names reveal intent: `calculate_invoice_total`, not `calc` or `process`.
  Booleans read as questions: `is_active`, `has_stock`.
- Full type hints on every public function, mypy `--strict` clean. Use
  `@dataclass(frozen=True, slots=True)` for value objects, `Enum` for fixed
  sets, `Decimal` for money, timezone-aware `datetime`.
- Google-style docstrings on public modules, classes and functions: *why* and
  contract, not a restatement of the code.
- Guard clauses over nested `if`s. Max nesting depth 3. Cyclomatic complexity
  <= 10.
- No magic numbers or strings: named constants or `Enum`.

### Robustness
- Custom exception hierarchy rooted in one `AppError`; raise specific errors,
  catch narrowly, never bare `except:` or `except Exception: pass`.
  Validate at the boundaries (API/CLI/config), trust inside the domain.
- `logging.getLogger(__name__)`, never `print`. Log events with context;
  never log secrets or personal data.
- Configuration from environment via a typed settings object
  (`pydantic-settings` or a frozen dataclass); no hard-coded secrets, URLs
  or paths.
- Resources via context managers. External calls get timeouts; retries are
  bounded and only for idempotent operations.
- No mutable default arguments, no global mutable state, no import-time side
  effects.

### Scalability
- Keep the domain free of framework imports so it survives framework changes.
- Make I/O boundaries explicit so they can become async, batched, cached or
  moved to a worker without touching business rules.
- Prefer generators/iterators for large data; avoid loading everything into
  memory.

## Anti-patterns to refuse
God classes, `utils.py` dumping grounds, deep inheritance trees (> 2 levels),
`isinstance` switches on your own types, business logic in views/routes/ORM
models, hidden I/O in constructors, `Any` without a reason, commented-out code,
and patterns added "for the future" (YAGNI).

## References
- `references/class-function-design.md`: **start here**. Six questions before
  writing, function rules, the six class shapes (value object, entity, port,
  use case, adapter, strategy family), requirement-to-pattern table, recipes
  for adding features without editing working code, self-review checklist
- `references/solid.md`: each principle with violation -> fix examples
- `references/design-patterns.md`: when/when-not and idiomatic Python code
- `references/architecture.md`: layout, layers, composition root, config, errors
- `references/testing.md`: test strategy, fakes, fixtures, coverage

Related skills: `python-rest-api` for HTTP endpoints (FastAPI, Flask,
Django), `python-logging` for logging setup and log quality,
`python-docs-comments` for docstrings, comments and API docs.
