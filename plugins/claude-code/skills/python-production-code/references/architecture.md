# Architecture, Layout and Cross-Cutting Concerns

## Project layout (src layout)

```
my-service/
├── pyproject.toml            # deps + ruff + mypy + pytest config (single source)
├── README.md
├── .pre-commit-config.yaml
├── src/my_service/
│   ├── __init__.py
│   ├── domain/               # entities, value objects, domain services, errors
│   │   ├── models.py
│   │   ├── policies.py
│   │   ├── ports.py          # Protocols the domain/app needs (repositories, clock…)
│   │   └── errors.py
│   ├── application/          # use cases: orchestrate domain + ports
│   │   ├── commands.py       # input DTOs (frozen dataclasses)
│   │   └── services.py
│   ├── infrastructure/       # adapters implementing ports: DB, HTTP, files, queues
│   │   ├── repositories.py
│   │   └── clients.py
│   ├── interfaces/           # delivery: CLI, REST API, workers
│   │   └── cli.py
│   ├── config.py             # typed settings from env
│   └── bootstrap.py          # composition root: the ONLY place that wires concretes
└── tests/
    ├── unit/                 # domain + application with fakes (fast, most tests)
    ├── integration/          # real DB/HTTP adapters
    └── conftest.py
```

For larger systems, split **by feature first, then by layer**
(`orders/domain`, `orders/application`, `billing/...`) so features scale
independently and can later become separate services.

## Dependency rule

```
interfaces ──► application ──► domain ◄── infrastructure
                    ▲                          │
                    └──────── ports ◄──────────┘ (implements)
```

- `domain` imports nothing from other layers and no frameworks.
- `application` imports `domain` only.
- `infrastructure` implements Protocols from `domain/ports.py`.
- `interfaces` call application services; they parse input and format
  output, nothing more.
- Enforce it with `import-linter` contracts in CI for medium/large projects.

## Composition root

```python
# bootstrap.py
def build_app(settings: Settings | None = None) -> Application:
    settings = settings or Settings.from_env()
    engine = create_engine(settings.database_url)
    return Application(
        place_order=PlaceOrder(
            orders=SqlOrderRepository(engine),
            pricing=create_pricing_policy(settings.pricing),
            notifier=EmailNotifier(settings.smtp_host),
        ),
    )
```

Tests build the same objects with fakes, without patching.

## Configuration

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MYSVC_", env_file=".env")
    database_url: str
    request_timeout_seconds: float = 5.0
    log_level: str = "INFO"
```

- Load once at startup, pass the object down (or the values it needs).
- Secrets come from the environment/secret manager; never committed.
- No dependency on pydantic? A `@dataclass(frozen=True)` with a
  `from_env()` classmethod is fine.

## Errors

```python
class AppError(Exception):
    """Root of every error this application raises on purpose."""


class DomainError(AppError): ...


class OrderNotFoundError(DomainError):
    def __init__(self, order_id: OrderId) -> None:
        super().__init__(f"Order {order_id} not found")
        self.order_id = order_id


class InfrastructureError(AppError): ...
```

- Raise specific errors; chain with `raise ... from exc`.
- Translate at boundaries: adapters turn vendor errors into `AppError`s,
  interfaces turn `AppError`s into HTTP status codes / exit codes.
- Catch only what you can handle. Let the rest crash loudly, logged once at
  the top level.

## Logging

```python
logger = logging.getLogger(__name__)
logger.info("order placed", extra={"order_id": str(order.id), "total": str(total)})
```

- Configure handlers/format once, in the entry point (JSON in production;
  `structlog` is a good choice).
- Levels: DEBUG diagnostics, INFO business events, WARNING recoverable,
  ERROR needs attention. Use `logger.exception` inside `except`.
- Never log secrets, tokens, passwords or personal data.

## Typing conventions

- `from __future__ import annotations` is unnecessary on 3.12+; use builtin
  generics (`list[str]`), `X | None`, `Self`, `TypeAlias`/`type` statements.
- Strong IDs: `OrderId = NewType("OrderId", str)`.
- Accept abstract (`Iterable`, `Mapping`, `Sequence`), return concrete.
- `Any` only at untyped third-party boundaries, with a comment.

## Async

Pick one model per service. If async, make the ports async
(`async def get(...)`), never call blocking I/O inside `async def`, and
use `asyncio.TaskGroup` for concurrency. Don't mix sync and async layers
ad hoc.

## Tooling baseline

| Concern | Tool |
|---|---|
| Env & deps | `uv` (lockfile committed) |
| Format + lint | `ruff format`, `ruff check` |
| Types | `mypy --strict` (or pyright strict) |
| Tests | `pytest`, `pytest-cov` (fail under 85-90%) |
| Layering | `import-linter` |
| Security | `ruff` `S` rules (bandit), `pip-audit` |
| Gate | `pre-commit` locally + same commands in CI |
