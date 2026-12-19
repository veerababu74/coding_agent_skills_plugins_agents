# Design Patterns: When, When Not, and How (Pythonic)

Rule of thumb: **name the problem first, then pick the pattern.** If you
can't name the problem, write the simple version.

| Problem you can name | Pattern |
|---|---|
| Several interchangeable algorithms/policies | Strategy |
| Pick an implementation from config/input | Factory / Registry |
| Persistence must not leak into business logic | Repository |
| Several writes must succeed or fail together | Unit of Work |
| Third-party API has the wrong shape | Adapter |
| Add retry/caching/logging without touching the class | Decorator |
| One event, many independent reactions | Observer / Domain events |
| Object needs many optional parts, built step by step | Builder |
| Fixed algorithm skeleton, varying steps | Template Method (prefer Strategy) |
| Simple entry point over a messy subsystem | Facade |
| Undoable/queueable operations | Command |

---

## Strategy

Use when behaviour varies by policy (pricing, discount, routing, export
format). In Python a Strategy is a `Protocol`; a plain function type works for
one-method strategies.

```python
class DiscountPolicy(Protocol):
    def discount_for(self, subtotal: Decimal) -> Decimal: ...


@dataclass(frozen=True, slots=True)
class PercentageDiscount:
    percent: Decimal

    def discount_for(self, subtotal: Decimal) -> Decimal:
        return (subtotal * self.percent / 100).quantize(CENT)


@dataclass(frozen=True, slots=True)
class NoDiscount:
    def discount_for(self, subtotal: Decimal) -> Decimal:
        return Decimal("0")
```

**Not when:** there's one algorithm and no realistic second one.

---

## Factory / Registry

Use to turn configuration or input into a concrete implementation, keeping
the `if/elif` in exactly one place (or none, with a registry).

```python
DiscountFactory = Callable[[Mapping[str, str]], DiscountPolicy]

_REGISTRY: dict[str, DiscountFactory] = {
    "none": lambda _: NoDiscount(),
    "percentage": lambda p: PercentageDiscount(Decimal(p["percent"])),
}


def create_discount(kind: str, params: Mapping[str, str]) -> DiscountPolicy:
    try:
        factory = _REGISTRY[kind]
    except KeyError:
        raise UnknownDiscountError(kind) from None
    return factory(params)
```

**Not when:** callers always know the concrete class; just construct it.

---

## Repository

A collection-like interface over persistence. The domain sees a `Protocol`;
infrastructure provides SQL/HTTP/in-memory implementations.

```python
class OrderRepository(Protocol):
    def get(self, order_id: OrderId) -> Order: ...
    def add(self, order: Order) -> None: ...


class SqlOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, order_id: OrderId) -> Order:
        row = self._session.get(OrderRow, order_id)
        if row is None:
            raise OrderNotFoundError(order_id)
        return row.to_domain()

    def add(self, order: Order) -> None:
        self._session.add(OrderRow.from_domain(order))


class InMemoryOrderRepository:  # used by tests: a fake, not a mock
    def __init__(self) -> None:
        self._orders: dict[OrderId, Order] = {}

    ...
```

Return **domain objects**, never ORM rows or dicts. One repository per
aggregate, not per table.

---

## Unit of Work

Groups repository changes into one transaction.

```python
class UnitOfWork(Protocol):
    orders: OrderRepository

    def __enter__(self) -> Self: ...
    def __exit__(self, *exc: object) -> None: ...  # rollback if not committed
    def commit(self) -> None: ...


def place_order(uow: UnitOfWork, cmd: PlaceOrderCommand) -> OrderId:
    with uow:
        order = Order.create(cmd.customer_id, cmd.lines)
        uow.orders.add(order)
        uow.commit()
    return order.id
```

**Not when:** each use case does a single write; the repository is enough.

---

## Adapter

Wrap a third-party client behind *your* interface so vendor changes stay in
one file.

```python
class PaymentGateway(Protocol):
    def charge(self, amount: Money, token: str) -> PaymentId: ...


class StripePaymentGateway:
    def __init__(self, client: stripe.StripeClient) -> None:
        self._client = client

    def charge(self, amount: Money, token: str) -> PaymentId:
        try:
            intent = self._client.payment_intents.create(
                amount=amount.minor_units, currency=amount.currency, payment_method=token
            )
        except stripe.StripeError as exc:
            raise PaymentFailedError(str(exc)) from exc
        return PaymentId(intent.id)
```

Translate vendor exceptions into your own at the adapter boundary.

---

## Decorator

Cross-cutting behaviour: either a function decorator, or an object that
implements the same Protocol and wraps another (best for DI).

```python
class CachingRateProvider:
    """Wraps any RateProvider; same interface, adds a TTL cache."""

    def __init__(self, inner: RateProvider, ttl: timedelta, clock: Clock) -> None:
        self._inner, self._ttl, self._clock = inner, ttl, clock
        self._cache: dict[str, tuple[datetime, Decimal]] = {}

    def rate(self, currency: str) -> Decimal:
        now = self._clock.now()
        cached = self._cache.get(currency)
        if cached and now - cached[0] < self._ttl:
            return cached[1]
        value = self._inner.rate(currency)
        self._cache[currency] = (now, value)
        return value
```

For function decorators use `functools.wraps` and `ParamSpec` to keep types.
For retries prefer `tenacity` over hand-rolled loops.

---

## Observer / Domain Events

Use when one action triggers several independent side effects (email,
analytics, audit). The domain records events; the application layer
dispatches them.

```python
@dataclass(frozen=True, slots=True)
class OrderPlaced:
    order_id: OrderId


Handler = Callable[[OrderPlaced], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: defaultdict[type, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: type[OrderPlaced], handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: OrderPlaced) -> None:
        for handler in self._handlers[type(event)]:
            handler(event)
```

**Not when:** there's exactly one reaction; a direct call is clearer. When
reactions must survive crashes, use a queue (outbox pattern), not in-memory.

---

## Builder

For objects with many optional parts. In Python, first try a dataclass with
defaults or keyword arguments; use a Builder only when construction is
multi-step or needs validation across steps.

```python
class ReportBuilder:
    def __init__(self, title: str) -> None:
        self._title = title
        self._sections: list[Section] = []

    def with_section(self, section: Section) -> Self:
        self._sections.append(section)
        return self

    def build(self) -> Report:
        if not self._sections:
            raise InvalidReportError("a report needs at least one section")
        return Report(self._title, tuple(self._sections))
```

---

## Facade

A small, friendly API over a complex subsystem (e.g. `ReportingService` that
hides querying, aggregation and rendering). Keep it thin: it delegates, it
doesn't contain logic.

## Command

Encapsulate a request as an object (`PlaceOrderCommand` dataclass) so it can
be validated, queued, logged or retried. Pairs naturally with use-case
handlers in the application layer.

---

## Patterns to avoid in Python

- **Singleton:** use a module-level instance created in the composition root,
  or inject one shared object. Singletons are hidden global state and hard to
  test.
- **Abstract base class for everything:** use `Protocol` unless you need
  shared implementation or runtime `isinstance` checks.
- **Deep Template Method hierarchies:** replace with composition (Strategy).
- **Service Locator:** hides dependencies; prefer explicit constructor
  injection.
