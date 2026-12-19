---
name: python-docs-comments
description: Write or improve Python docstrings, inline comments, API documentation (OpenAPI descriptions, examples) and module/README docs so code is self-explanatory to any developer. Use when asked to document, comment, explain code in-place, add docstrings, improve readability, or when writing new public modules, classes, functions or REST endpoints.
---

# Docstrings and Comments That Help

**The code says *what* and *how*; docs and comments say *why*, *the contract*,
and *the traps*.** If a comment only restates the code, delete it and improve
the names instead.

## Docstrings (Google style, enforced by ruff `D` rules)

Required on every public module, class, function, method and endpoint.
Private helpers get one when the intent isn't obvious from the name.

```python
def reserve_stock(sku: str, quantity: int, *, hold_for: timedelta = DEFAULT_HOLD) -> Reservation:
    """Hold ``quantity`` units of ``sku`` so concurrent checkouts can't oversell.

    The hold expires after ``hold_for`` unless confirmed with
    ``Reservation.confirm()``; expired holds are released by the nightly sweeper.

    Args:
        sku: Stock-keeping unit; must exist in the catalogue.
        quantity: Units to hold; must be positive.
        hold_for: How long to keep the hold before it lapses.

    Returns:
        The reservation, whose ``id`` is needed to confirm or cancel.

    Raises:
        UnknownSkuError: ``sku`` is not in the catalogue.
        InsufficientStockError: fewer than ``quantity`` units are free.
    """
```

- **Summary line**: imperative mood, one line, ends with a period, says the
  *purpose* ("Hold stock so ..."), not the mechanics ("Loops over ...").
- **Body** (optional): behaviour a caller must know: side effects, ordering,
  thread-safety, performance, idempotency.
- **Args / Returns / Raises / Yields**: describe meaning and constraints, not
  types (type hints already show those). Document every exception a caller
  should handle.
- **Classes**: what the object represents and its invariants; `__init__`
  args go in the `__init__` docstring or the class docstring, consistently.
- **Modules**: first line says what lives here; optionally a usage example.
- **Examples**: add an `Example:` block for non-obvious APIs; keep it
  runnable (doctest-able when practical).
- Keep docstrings true: update them in the same change as the code.

## Inline comments: when to write one

Write a comment when a reader would otherwise ask "why?":

```python
# Stripe rejects amounts above 99,999,999 minor units; split large refunds.
# Sorting first makes the dedupe O(n log n) instead of O(n^2) for big imports.
# Deliberately broad: one failing subscriber must not stop the others.
# Workaround for psycopg#1234: server-side cursors leak on early close.
```

Good reasons: business rules and their source, non-obvious decisions and
rejected alternatives, workarounds (with issue link), performance or
security subtleties, regex/bit-twiddling explanations, units (`timeout_s`).

Don't write:
- Restatements: `i += 1  # increment i`
- Commented-out code: delete it; git remembers.
- Change logs or author names: that's what git is for.
- Section banners inside functions: extract a well-named function instead.
- Apologies or vague notes: `# hack`, `# fix later`.

Markers: `TODO(TICKET-123): <what and why>` and `FIXME(TICKET-123): ...`
always carry a ticket. `# noqa: XXX` and `# type: ignore[code]` always carry
a short justification.

## REST API documentation
- Every endpoint: `summary`, a `description` (behaviour, auth, side effects),
  documented `responses` for each non-2xx status, and request/response
  **examples**.
- Schema fields: `Field(description=..., examples=[...])`, with constraints
  expressed as validation (`gt=0`, `max_length=...`), so docs and checks never
  drift apart.
- Tag endpoints by resource; describe auth schemes in the OpenAPI security
  section.
- FastAPI generates OpenAPI from this. For Flask use `flask-smorest` or
  `apispec`; for Django REST Framework use `drf-spectacular` with
  `@extend_schema`.

## Project-level docs
- `README.md`: purpose, quick start, architecture sketch, how to run
  tests/checks, configuration table (env var, default, meaning).
- Architecture Decision Records in `docs/adr/NNNN-title.md` (context,
  decision, consequences) for choices future devs will question.
- `CHANGELOG.md` for libraries (Keep a Changelog format).

## When asked to document existing code
1. Read the code and its tests to learn the real behaviour (don't guess).
2. Add or repair docstrings for the public API first, then add *why*
   comments where intent is non-obvious, and delete noise comments.
3. **Never change behaviour** while documenting. If you spot a bug, report
   it separately.
4. Run `ruff check --select D .` to confirm coverage.
