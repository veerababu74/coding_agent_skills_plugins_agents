---
name: python-testing
description: Design and write thorough, maintainable pytest suites for Python - what to test for each kind of class (domain model, service, adapter, API endpoint), fakes instead of mocks, contract tests for Protocol implementations, property-based tests with hypothesis, API tests for FastAPI/Flask/Django, integration tests with real databases, regression tests for bugs, coverage and mutation testing. Use when writing new code (tests go with it), adding tests to untested code, raising coverage, reproducing a bug, or when the quality gate reports missing tests or failing tests.
---

# Proper Testing

New code ships with its tests in the same change. A test suite is good when
a developer can refactor freely (tests check behaviour, not wiring), a bug
cannot return (every fix starts with a failing test), and a newcomer learns
the rules of the system by reading test names.

## What to test, per kind of class

| You wrote | Test | With |
|---|---|---|
| Value object / entity | Invariants (invalid input raises), equality, every method's rule, edge values (0, empty, max, rounding) | Plain asserts, `parametrize`, hypothesis for invariants |
| Strategy / policy | Each implementation's rule; the registry returns the right one and rejects unknown keys | `parametrize` over implementations |
| Application service | Each use-case outcome: success effects (stored, event published), each failure (raises domain error, nothing stored) | In-memory fakes for every port, `FixedClock` |
| Adapter (repository, client) | It honours the Protocol's contract against the real technology | Contract test + real DB/container or recorded HTTP |
| API endpoint | Status codes, response schema, problem+json errors, auth (401/403/404), validation (422), headers | Framework test client with the app factory and fake services |
| CLI / worker | Exit codes and output for success and failure | `capsys`, `CliRunner`, direct `main(argv)` calls |
| Bug fix | A test that fails before the fix and passes after, named after the bug | Lowest layer that reproduces it |

Skip tests for: pure wiring (`bootstrap.py`), re-exports, constants, and
framework code. Don't test private methods directly; test the behaviour
that uses them.

## Rules (summary)

- `test_<unit>_<behaviour>_<condition>`; Arrange / Act / Assert with blank lines.
- One behaviour per test; many asserts are fine if they describe one outcome.
- **Fakes over mocks.** `InMemoryOrderRepository` that really stores data.
  `Mock()` only to observe an outbound side effect, never for the project's
  own modules; no `patch()` of your own code (inject instead).
- Deterministic: inject clocks and ID generators; no sleep, network,
  real time or test order dependence; seed randomness.
- Fixtures build objects (`conftest.py`); keep them small and explicit.
- Assert on errors precisely: `pytest.raises(OrderNotFound, match="o-42")`.
- Every Protocol with more than one implementation gets a **contract test**
  that all implementations (including the fake) must pass.
- Mark slow/external tests (`@pytest.mark.integration`) and keep the
  default run fast (< ~10 s for unit tests).

Recipes for each test type, verified against current pytest and
hypothesis: [references/test-recipes.md](references/test-recipes.md).

## Coverage and test quality

- Gate: `--cov-fail-under=85` overall (the scaffold sets it), 90%+ for
  `domain`/`application`. Use branch coverage (`--cov-branch`).
- Coverage proves lines ran, not that they're checked. For critical
  modules, run mutation testing (`mutmut run`) and kill surviving mutants
  with better assertions.
- The stop hook blocks finishing when a changed module has no test that
  imports it, when tests fail, or when coverage drops below the floor.

## Workflow

1. Before coding: list the behaviours (happy path, each rule, each
   failure, edges). They become test names.
2. Write the test with the code (test-first for bugs and tricky rules).
3. `uv run pytest -q` green, then `uv run pytest --cov` above the floor.
4. Read the test names top to bottom: do they describe the feature?
