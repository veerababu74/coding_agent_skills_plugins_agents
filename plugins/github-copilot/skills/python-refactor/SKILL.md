---
name: python-refactor
description: Safely refactor existing Python code toward SOLID, clean layering and appropriate design patterns in small, behaviour-preserving, test-protected steps. Use when asked to refactor, clean up, restructure, decouple, untangle legacy code, remove duplication, or make Python code more maintainable or testable.
---

# Safe Python Refactoring

Refactoring changes structure, **never behaviour**. Each step is small,
verified and reversible.

## Process

1. **Map.** Read the code. List the smells you see (table below), ranked by
   maintenance cost. Share the plan (3-7 steps) before large changes.
2. **Pin behaviour.** If tests are missing or weak, first write
   *characterisation tests* that capture current behaviour (including odd
   behaviour; note suspected bugs, don't fix them silently).
3. **Step.** Apply one refactoring at a time. After each step run
   `ruff check . && mypy . && pytest -q`. Green -> next step. Red -> revert
   that step and take a smaller one.
4. **Keep the public API stable** unless asked. If it must change, leave a
   deprecated shim (`warnings.warn(..., DeprecationWarning, stacklevel=2)`).
5. **Summarise**: smells removed, patterns introduced (and why), API
   changes, suspected bugs found, follow-ups.

Never mix a refactor with a feature or bug fix in the same step.

## Smell -> refactoring map

| Smell | Refactoring |
|---|---|
| Long function (> ~30 lines) | Extract Function; name each step by intent |
| Long parameter list (> 4) | Introduce Parameter Object (frozen dataclass) |
| God class / many responsibilities | Extract Class per responsibility; service orchestrates |
| `if/elif` or `match` on a type/kind that keeps growing | Replace Conditional with Strategy + registry |
| Same `if` checks repeated in many places | Polymorphism or a single policy object |
| Business logic constructs clients / reads env / calls `now()` | Extract Protocol + constructor injection; wire in composition root |
| Logic in routes, views, CLI handlers or ORM models | Move to application service / domain model |
| Duplicated code | Extract Function/Class; only after the 3rd copy (rule of three) |
| `dict`s passed around with known keys | Replace with dataclass / `TypedDict` |
| Primitive obsession (str IDs, float money) | Value objects, `NewType`, `Decimal` |
| Deep inheritance / Template Method chains | Replace Inheritance with Composition |
| Vendor SDK calls scattered everywhere | Introduce Adapter behind a Protocol |
| Retry/caching/logging tangled into logic | Extract Decorator |
| Several side effects after one action | Domain events / Observer |
| `utils.py`/`helpers.py` grab-bag | Move each function next to its only caller or into a named module |
| Global mutable state / Singleton | Instance created in composition root, injected |
| Broad `except Exception` | Narrow to specific exceptions; custom hierarchy |

## Legacy code with no seams

Use the *Strangler* approach: put a Protocol in front of the legacy piece,
make the old code the first implementation (Adapter), move callers to the
Protocol, then replace the implementation behind it incrementally.

## Stop when
The code is clear and the next change the user cares about is easy. Don't
refactor for its own sake or introduce patterns without a named problem.
