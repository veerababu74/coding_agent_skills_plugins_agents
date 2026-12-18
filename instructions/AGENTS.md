# Engineering Standards: Python

These rules apply to every Python change in this repository. Goal: code any
developer can understand quickly, change safely, and scale without rewrites.
**Clarity over cleverness. Simple over pattern-heavy.**

## Workflow
1. Read surrounding code and `pyproject.toml` first; match existing conventions.
2. For non-trivial work, state the design in a few lines before coding:
   responsibilities, layer of each, Protocols between them, pattern (if any) and why.
3. Write code + tests together.
4. Before finishing, run and fix: `ruff format . && ruff check --fix . && mypy . && pytest -q`
   (prefix with `uv run` if the project uses uv).
5. Summarise what changed, design decisions, and anything not done.

## Architecture
- `src/` layout; layers `domain` (pure rules, no I/O) <- `application` (use cases)
  <- `infrastructure` (DB/HTTP/files adapters) and `interfaces` (CLI/API).
  Dependencies point inward only. Domain imports no frameworks.
- Abstractions are `typing.Protocol`s in `domain/ports.py`; injected via `__init__`.
- All concrete wiring happens in one composition root (`bootstrap.py`).
- Split large systems by feature first, then by layer.

## SOLID
- **SRP**: one reason to change per class/function; functions <= ~30 lines,
  <= 4 params (else a parameter dataclass); modules <= ~300 lines.
- **OCP**: extend via new classes (Strategy + registry), not growing `if/elif` on kinds.
- **LSP**: overrides keep the parent contract; never raise `NotImplementedError` for inherited behaviour.
- **ISP**: small role-based Protocols (`OrderReader`, `OrderWriter`).
- **DIP**: business logic never constructs DB/HTTP clients, reads env vars, or calls `datetime.now()`;
  it receives them.

## Design patterns
Use one only when it solves a problem you can name: Strategy, Factory/Registry,
Repository, Unit of Work, Adapter (wrap vendor SDKs), Decorator (retry/cache/log),
Observer/domain events, Builder, Facade, Command. Prefer composition over
inheritance (max 2 levels). No Singletons, no Service Locator.

## Code style
- Intent-revealing names; booleans as questions (`is_valid`). No abbreviations.
- Full type hints, `mypy --strict` clean; no `Any` without a comment.
- `@dataclass(frozen=True, slots=True)` for value objects, `Enum` for fixed sets,
  `Decimal` for money, timezone-aware `datetime`, `NewType` for IDs.
- Google-style docstrings on public API explaining *why* and the contract.
- Guard clauses; nesting <= 3; cyclomatic complexity <= 10; no magic numbers.
- No mutable defaults, global mutable state, import-time side effects,
  commented-out code, or `utils.py` grab-bags.

## Errors, logging, config
- One `AppError` root; specific subclasses; `raise ... from exc`; catch narrowly;
  never bare `except`. Adapters translate vendor errors; interfaces map errors to HTTP/exit codes.
- `logging.getLogger(__name__)`, never `print`; never log secrets or personal data.
- Typed settings from environment, loaded once; no hard-coded secrets/URLs/paths.
- Timeouts on all external calls; bounded retries only for idempotent operations.

## Testing
- pytest; most tests are fast unit tests of domain/application using in-memory **fakes**
  (not mocks of our own code, no `patch` of internal modules).
- Integration tests for each adapter against real infrastructure.
- One behaviour per test, AAA layout, `test_<unit>_<behaviour>_<condition>` names.
- Every bug fix starts with a failing test. Coverage floor 85%.

## Skills
Detailed guidance lives in the skills `python-production-code` (with references on
SOLID, patterns, architecture, testing), `python-code-review`, `python-refactor`
and `python-scaffold`. Load the relevant one for any substantial task.
