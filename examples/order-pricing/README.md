# order-pricing: reference implementation

A small but complete service that shows the kit's standards working together.
Read it before writing your own feature: every rule in `AGENTS.md` appears here
in real, tested code: a CLI **and** a FastAPI REST API over the same domain
(73 tests, 99% coverage, mypy strict, ruff clean (incl. security rules), design + security checks clean, layer contracts enforced,
and zero findings from `tools/design_check.py`).

```bash
make install && make check
uv run order-pricing --customer c-42 --line BOOK:12.50:2 --line PEN:1.20:10 \
    --discount bulk --param min_quantity=10 --param percent=20
# order 53d9...: subtotal 37.00 - discount 2.40 = total 34.60

APP_LOG_JSON=true uv run order-pricing-api          # http://127.0.0.1:8000/docs
curl -i -X POST localhost:8000/v1/orders -H 'content-type: application/json' \
  -d '{"customer_id":"c-42","lines":[{"sku":"BOOK","unit_price":"12.50","quantity":2}],
       "discount":{"kind":"percentage","params":{"percent":"10"}}}'
# HTTP/1.1 201 Created · Location: .../v1/orders/<id> · X-Request-ID: ...
```

## REST API (`interfaces/api/`)

| Endpoint | Behaviour |
|---|---|
| `POST /v1/orders` | 201 + `Location`; 422 problem+json with per-field `errors` |
| `GET /v1/orders/{id}` | 200, or 404 problem+json |
| `GET /v1/orders?limit=&offset=` | Paginated (`limit` capped at 100), `next_offset` |
| `GET /health/live`, `/health/ready` | Probes |

- `app.py`: app factory; `dependencies.py`: `Annotated[..., Depends()]` providers
- `schemas.py`: separate input/output models, `extra="forbid"`, money as strings
- `errors.py`: the **one** domain-error-to-HTTP mapping (RFC 9457 problem details)
- `middleware.py`: request id (accepted or generated, echoed, bound to all logs),
  one access-log line per request, last-resort 500 without leaking internals
- `logging_config.py`: JSON logs with `service`, `request_id`, redaction

The domain and application layers did not change when the API was added:
that is the architecture working.

## Database (`infrastructure/sql/`, `migrations/`)

Set `APP_DATABASE_URL` to store orders in SQL with SQLAlchemy 2.x (SQLite or
PostgreSQL via `uv sync --extra postgres`). Typed `Mapped[...]` table models
stay separate from domain models; money is `Numeric(12, 2)`, times are UTC-aware,
relationships are `lazy="raise"`, and Alembic owns the schema.

```bash
export APP_DATABASE_URL="sqlite:///orders.db"
make migrate                        # alembic upgrade head
make migration m="add order notes"  # after editing tables.py; read the script
make migrations-check               # models and migrations agree (also a test)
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
| **Repository** | `infrastructure/repositories.py`, `infrastructure/sql/` | In-memory, JSON and SQLAlchemy adapters pass one contract test; mapping stays in the adapter |
| **Observer** | `infrastructure/events.py` | Side effects subscribe to `OrderPlaced`; a failing subscriber is isolated |
| **Command** | `application/commands.py` | Immutable request objects decoupled from CLI parsing |
| **Composition root** | `bootstrap.py` | The only module that chooses concrete classes (config picks the storage) |
| **Value objects** | `domain/models.py` | Frozen dataclasses validate in `__post_init__`; invalid states can't exist |
| **Error hierarchy** | `domain/errors.py` | `AppError` root; CLI maps domain errors to exit code 2 |
| **Fakes over mocks** | `tests/conftest.py` | `FixedClock`, `RecordingEventPublisher`, `InMemoryOrderRepository` |
| **Adapter (HTTP)** | `interfaces/api/` | Routes translate HTTP <-> use cases; zero business rules |
| **Structured logging** | `logging_config.py`, `middleware.py` | Constant messages + `extra`, request id on every line |
| **API tests** | `tests/api/` | Status codes, headers and problem bodies through `TestClient` |

## Try extending it
Add a "buy X get Y free" discount: one dataclass in `domain/discounts.py`, one
line in `_BUILDERS`, one parametrised test case. If you need to touch anything
else, the design has a problem.

## Documentation

`docs/architecture.md` describes the components and every end-to-end scenario
with sequence diagrams; `docs/modules/` has one page per package (what is
inside, how it works, how it connects, examples, Mermaid diagrams). Refresh
the generated parts after a code change with `make docs-outline`; `make docs`
checks the pages (part of `make check`) and `make docs-render` renders every
diagram (needs Node).
