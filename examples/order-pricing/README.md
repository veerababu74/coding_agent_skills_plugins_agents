# order-pricing: reference implementation

A small but complete service that shows the kit's standards working together.
Read it before writing your own feature: every rule in `AGENTS.md` appears here
in real, tested code (38 tests, 99% coverage, mypy strict, ruff clean, layer
contracts enforced).

```bash
make install && make check
uv run order-pricing --customer c-42 --line BOOK:12.50:2 --line PEN:1.20:10 \
    --discount bulk --param min_quantity=10 --param percent=20
# order 53d9...: subtotal 37.00 - discount 2.40 = total 34.60
```

## Where to find each principle

| Principle / pattern | Where | What to notice |
|---|---|---|
| **Single Responsibility** | `application/place_order.py` | The use case only orchestrates; pricing, storage, events live elsewhere |
| **Open/Closed** + **Strategy** | `domain/discounts.py` | New discount = new class + one registry line; no existing code edited |
| **Factory / Registry** | `create_discount_policy` | The only place that maps a string to a class; unknown kinds raise a domain error |
| **Liskov** | every `DiscountPolicy` | All honour the same contract: return a non-negative amount, never raise for valid lines |
| **Interface Segregation** | `domain/ports.py` | `OrderReader` / `OrderWriter`; `PlaceOrder` depends only on `OrderWriter` |
| **Dependency Inversion** | `PlaceOrder.__init__` | Receives Protocols; never builds storage, reads env, or calls `datetime.now()` |
| **Repository** | `infrastructure/repositories.py` | In-memory and JSON adapters, interchangeable; mapping stays in the adapter |
| **Observer** | `infrastructure/events.py` | Side effects subscribe to `OrderPlaced`; a failing subscriber is isolated |
| **Command** | `application/commands.py` | Immutable request objects decoupled from CLI parsing |
| **Composition root** | `bootstrap.py` | The only module that chooses concrete classes (config picks the storage) |
| **Value objects** | `domain/models.py` | Frozen dataclasses validate in `__post_init__`; invalid states can't exist |
| **Error hierarchy** | `domain/errors.py` | `AppError` root; CLI maps domain errors to exit code 2 |
| **Fakes over mocks** | `tests/conftest.py` | `FixedClock`, `RecordingEventPublisher`, `InMemoryOrderRepository` |

## Try extending it
Add a "buy X get Y free" discount: one dataclass in `domain/discounts.py`, one
line in `_BUILDERS`, one parametrised test case. If you need to touch anything
else, the design has a problem.
