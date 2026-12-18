# SOLID in Idiomatic Python

Each principle: the smell, the fix, and how to tell you've overdone it.

---

## S: Single Responsibility

> A module/class/function should have one reason to change.

**Smell:** a class that validates, computes, persists *and* notifies.

```python
# BAD: four reasons to change
class OrderService:
    def place(self, data: dict) -> None:
        if not data.get("items"):
            raise ValueError("empty")
        total = sum(i["price"] * i["qty"] for i in data["items"])
        conn = psycopg.connect("postgres://prod")          # hidden I/O
        conn.execute("INSERT INTO orders ...", (total,))
        smtplib.SMTP("mail").sendmail(...)                  # side effect
```

```python
# GOOD: each collaborator has one job; the service only orchestrates
class PlaceOrder:
    def __init__(
        self,
        orders: OrderRepository,
        pricing: PricingPolicy,
        notifier: Notifier,
    ) -> None:
        self._orders = orders
        self._pricing = pricing
        self._notifier = notifier

    def execute(self, command: PlaceOrderCommand) -> OrderId:
        order = Order.create(command.customer_id, command.lines)  # domain validates
        order.apply_total(self._pricing.total_for(order))
        self._orders.add(order)
        self._notifier.order_placed(order)
        return order.id
```

**Overdone when:** you have a class per line of code. "One reason to change"
is about *actors/concerns*, not about one method per class.

---

## O: Open/Closed

> Open for extension, closed for modification.

**Smell:** every new variant means editing an `if/elif` chain.

```python
# BAD
def shipping_cost(method: str, weight: Decimal) -> Decimal:
    if method == "standard":
        return weight * Decimal("1.0")
    elif method == "express":
        return weight * Decimal("2.5") + 5
    elif method == "drone":   # edit #3 to this function...
        ...
```

```python
# GOOD: Strategy + registry; new method = new class, no edits elsewhere
class ShippingStrategy(Protocol):
    def cost(self, weight: Decimal) -> Decimal: ...

@dataclass(frozen=True, slots=True)
class StandardShipping:
    rate: Decimal = Decimal("1.0")
    def cost(self, weight: Decimal) -> Decimal:
        return weight * self.rate

@dataclass(frozen=True, slots=True)
class ExpressShipping:
    rate: Decimal = Decimal("2.5")
    surcharge: Decimal = Decimal("5")
    def cost(self, weight: Decimal) -> Decimal:
        return weight * self.rate + self.surcharge

SHIPPING_STRATEGIES: Mapping[str, ShippingStrategy] = {
    "standard": StandardShipping(),
    "express": ExpressShipping(),
}
```

**Overdone when:** you build a plugin system for two variants that never
change. A `match` over a closed `Enum` you own is fine.

---

## L: Liskov Substitution

> Any subtype must be usable wherever its base type is expected.

**Smell:** overrides that raise `NotImplementedError`, tighten preconditions,
or return a different kind of thing.

```python
# BAD: ReadOnlyRepository breaks callers that expect add() to work
class Repository:
    def add(self, item: Item) -> None: ...
class ReadOnlyRepository(Repository):
    def add(self, item: Item) -> None:
        raise NotImplementedError
```

```python
# GOOD: model the real capabilities (see ISP) instead of inheriting and refusing
class ItemReader(Protocol):
    def get(self, item_id: ItemId) -> Item: ...
class ItemWriter(Protocol):
    def add(self, item: Item) -> None: ...
```

Checklist for an override: same or wider parameter types, same or narrower
return type, no new exception types, invariants of the parent still hold.

---

## I: Interface Segregation

> Clients shouldn't depend on methods they don't use.

```python
# BAD: a report generator now depends on delete()
class UserStore(Protocol):
    def get(self, uid: UserId) -> User: ...
    def list_active(self) -> Iterable[User]: ...
    def save(self, user: User) -> None: ...
    def delete(self, uid: UserId) -> None: ...
```

```python
# GOOD: role interfaces; one concrete class may implement several
class ActiveUserLister(Protocol):
    def list_active(self) -> Iterable[User]: ...

class MonthlyReport:
    def __init__(self, users: ActiveUserLister) -> None:
        self._users = users
```

`typing.Protocol` gives structural typing: implementations don't need to
inherit anything, which keeps infrastructure decoupled from the domain.

---

## D: Dependency Inversion

> High-level policy depends on abstractions; details depend on the same
> abstractions.

```python
# BAD: business rule welded to infrastructure and wall-clock time
class SubscriptionRenewer:
    def renew_due(self) -> None:
        db = PostgresClient(os.environ["DB_URL"])
        for sub in db.query("..."):
            if sub.expires_at < datetime.now():
                ...
```

```python
# GOOD: inject the port and the clock; trivial to test and to swap
class Clock(Protocol):
    def now(self) -> datetime: ...

class SubscriptionRenewer:
    def __init__(self, subscriptions: SubscriptionRepository, clock: Clock) -> None:
        self._subscriptions = subscriptions
        self._clock = clock

    def renew_due(self) -> int:
        due = self._subscriptions.expiring_before(self._clock.now())
        for subscription in due:
            subscription.renew()
            self._subscriptions.save(subscription)
        return len(due)
```

Where do the concrete classes come from? **The composition root** only:

```python
# bootstrap.py
def build_renewer(settings: Settings) -> SubscriptionRenewer:
    return SubscriptionRenewer(
        subscriptions=PostgresSubscriptionRepository(settings.database_url),
        clock=SystemClock(),
    )
```

Plain constructor injection is enough for most projects. Reach for a DI
container (`dependency-injector`, `punq`) only when the wiring itself becomes
hard to read.
