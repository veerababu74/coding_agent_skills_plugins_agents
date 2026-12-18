# Designing Each Class and Function

Use this every time you create or change a class or function. The goal: the
next developer understands it in one read, reuses it without copying, and
adds the next feature by **adding** code, not editing working code.

`design_check.py` (codes `PCDxxx` below) enforces the mechanical parts
automatically after every edit; this guide covers the judgement.

---

## 1. Before you write: answer six questions

1. **What is its one responsibility?** Say it in one sentence *without "and"*.
   If you can't, it's two units. (PCD101, PCD201)
2. **Which layer does it live in?** Domain (rules), application (use case),
   infrastructure (I/O adapter) or interfaces (HTTP/CLI). It may only depend
   inward. (PCD503)
3. **What does it need from outside?** Every collaborator that does I/O or
   varies (DB, HTTP, clock, config, other policies) is a `Protocol` received
   through `__init__`, never created inside. (PCD501, PCD502)
4. **What will change next?** Name the likely next variant (a new payment
   method, a new export format, a new notification channel). That is your
   **extension point**: put a Protocol there so the variant is a new class.
   (PCD301)
5. **Which kind of unit is it?** Pick from the table in section 3; each kind
   has a fixed shape.
6. **What's the name?** The responsibility as a noun (class) or the outcome as
   a verb phrase (function): `InvoiceRenderer`, `calculate_invoice_total`.
   Never `Manager`, `Helper`, `Utils`, `process`, `handle`. (PCD701, PCD702)

If question 4 has no realistic answer, **don't add an abstraction** (YAGNI).
Plain functions and dataclasses are the default.

---

## 2. Functions

| Rule | Why | Check |
|---|---|---|
| One level of abstraction; <= ~30 lines | Readable top to bottom like a story | PCD101 |
| <= 5 parameters; group the rest in a frozen dataclass | Call sites stay readable; adding a field doesn't break callers | PCD102 |
| No boolean flag that switches behaviour | A flag means two functions | PCD103 |
| Pure where possible: inputs in, result out | Trivial to test and reuse | |
| Guard clauses first, happy path last, nesting <= 3 | Fewer branches to hold in your head | ruff C90 |
| Full type hints; accept abstract types (`Iterable`, `Mapping`), return concrete ones | Callers know the contract | mypy |
| Raise specific errors; never return `None` to mean "failed" | Failures can't be ignored silently | |
| Docstring states purpose, Args, Returns, Raises | Users don't need to read the body | ruff D |

```python
# Bad: does three things, flag parameter, hidden I/O, vague name
def process(order_id, send_email=True):
    order = db.query(...)  # hidden global dependency
    ...  # 60 lines of pricing + persistence + email


# Good: each step is a named function; dependencies explicit
def calculate_order_total(lines: Sequence[OrderLine], discount: DiscountPolicy) -> Decimal:
    """Return the payable total after ``discount``; never negative."""
    subtotal = sum((line.subtotal for line in lines), start=ZERO)
    return max(subtotal - discount.discount_for(lines), ZERO)
```

---

## 3. The six kinds of class, and their shapes

Almost every class in a well-designed service is one of these. Pick the kind
first; the shape follows.

### 3.1 Value object: immutable data with rules
```python
@dataclass(frozen=True, slots=True)
class Money:
    """An amount in one currency. Always valid once constructed."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if self.amount.as_tuple().exponent < -2:
            raise InvalidMoneyError(f"{self.amount} has more than 2 decimals")

    def add(self, other: Self) -> Self:
        if other.currency != self.currency:
            raise CurrencyMismatchError(self.currency, other.currency)
        return replace(self, amount=self.amount + other.amount)
```
Frozen, validated in `__post_init__`, behaviour returns new instances. Use
for money, ids, emails, date ranges and quantities instead of raw primitives.

### 3.2 Entity / aggregate: identity plus business rules
```python
@dataclass
class Subscription:
    """A customer's plan. Owns the rules for its own state changes."""

    id: SubscriptionId
    plan: Plan
    status: SubscriptionStatus
    renews_on: date

    def cancel(self, today: date) -> None:
        if self.status is SubscriptionStatus.CANCELLED:
            raise AlreadyCancelledError(self.id)
        self.status = SubscriptionStatus.CANCELLED
        self.renews_on = today
```
State changes go through methods that enforce invariants (no
`sub.status = ...` from outside). No I/O, no framework imports.

### 3.3 Port: what the core needs from the outside world
```python
class SubscriptionRepository(Protocol):
    def get(self, subscription_id: SubscriptionId) -> Subscription: ...
    def save(self, subscription: Subscription) -> None: ...


class Clock(Protocol):
    def today(self) -> date: ...
```
Small and role-based (Interface Segregation); lives in `domain/ports.py`;
named for the role, not the technology (`SubscriptionRepository`, not
`PostgresThing`).

### 3.4 Use case / application service: orchestrates one action
```python
class CancelSubscription:
    """Cancels a subscription and notifies the customer."""

    def __init__(
        self, subscriptions: SubscriptionRepository, notifier: Notifier, clock: Clock
    ) -> None:
        self._subscriptions = subscriptions
        self._notifier = notifier
        self._clock = clock

    def execute(self, command: CancelSubscriptionCommand) -> None:
        subscription = self._subscriptions.get(command.subscription_id)
        subscription.cancel(self._clock.today())
        self._subscriptions.save(subscription)
        self._notifier.subscription_cancelled(subscription)
```
One public method; reads like a recipe; no business rules of its own (those
live in the entity or policy); every collaborator injected.

### 3.5 Adapter: implements a port with real technology
```python
class SqlSubscriptionRepository:
    """SubscriptionRepository backed by SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session  # received, not created (PCD501)

    def get(self, subscription_id: SubscriptionId) -> Subscription:
        row = self._session.get(SubscriptionRow, subscription_id)
        if row is None:
            raise SubscriptionNotFoundError(subscription_id)
        return row.to_domain()
```
Lives in `infrastructure/`; translates vendor types and errors into domain
ones; no business decisions.

### 3.6 Strategy family + registry: interchangeable behaviour
```python
class NotificationChannel(Protocol):
    def send(self, recipient: Recipient, message: Message) -> None: ...


@dataclass(frozen=True, slots=True)
class EmailChannel:
    mailer: Mailer

    def send(self, recipient: Recipient, message: Message) -> None:
        self.mailer.send(recipient.email, message.subject, message.body)


@dataclass(frozen=True, slots=True)
class SmsChannel:
    sms: SmsGateway

    def send(self, recipient: Recipient, message: Message) -> None:
        self.sms.send(recipient.phone, message.short_text)


# composition root
CHANNELS: Mapping[str, NotificationChannel] = {
    "email": EmailChannel(mailer),
    "sms": SmsChannel(sms_gateway),
}
```
Replaces `if kind == "email" ... elif kind == "sms" ...` (PCD301). New
channel = new class + one registry line.

---

## 4. Choosing a pattern: from the requirement to the shape

| The requirement says... | Pattern | New variant costs |
|---|---|---|
| "support X, Y, and later Z" (formats, providers, pricing rules) | Strategy + registry | 1 class + 1 line |
| "pick the implementation from config" | Factory/registry in the composition root | 1 line |
| "store/load X" | Repository port + adapter | 1 adapter class |
| "call vendor API X" | Adapter behind your own Protocol | 1 adapter class |
| "also do Y whenever X happens" | Domain event + subscriber (Observer) | 1 handler + 1 subscribe line |
| "add retry/caching/timing/logging to X" | Decorator implementing the same Protocol | 1 wrapper class |
| "these writes must succeed together" | Unit of Work | none |
| "build a complex object step by step" | Builder (or a dataclass with defaults first) | none |
| "undo/queue/audit actions" | Command objects + handlers | 1 command + 1 handler |
| one fixed algorithm, no variants in sight | **No pattern: a function** | n/a |

Full examples: `design-patterns.md`. Prefer composition over inheritance;
inherit only from ABCs/Protocols or for true "is-a" with no refused methods
(PCD401).

---

## 5. Adding features without editing working code (recipes)

| New feature | Do this | Don't do this |
|---|---|---|
| New variant of a behaviour (payment method, export format) | New Strategy class; register it | Add an `elif` branch |
| New storage or vendor | New adapter implementing the existing Protocol; switch it in `bootstrap.py` | Edit the use case |
| New side effect ("send Slack message when order placed") | New event handler; subscribe it in the composition root | Add a call inside the use case |
| Cross-cutting concern (retry, cache, metrics) | Decorator class wrapping the Protocol | Sprinkle try/except or caching into business code |
| New field on an input | Add it to the command/schema dataclass with a default | Add a 6th positional parameter |
| New endpoint | Thin handler calling a new or existing use case | Business logic in the route |
| New business rule on an entity | Method on the entity or a policy object | Checks scattered across services |

If a feature forces you to edit several existing classes, stop: an extension
point is missing. Refactor first (add the Protocol), then add the feature.

---

## 6. After you write: self-review checklist

- [ ] One responsibility, stated in one sentence without "and" (PCD101/201/202)
- [ ] Function <= ~30 lines, <= 5 params, no positional bool flags (PCD101-103)
- [ ] No `if/elif`/`match` on kinds or types that will grow (PCD301)
- [ ] Subclasses honour every inherited method (PCD401)
- [ ] No DB/HTTP/file/clock/env access created or read inside core logic or constructors (PCD501-502)
- [ ] Domain imports no framework (PCD503); dependencies point inward
- [ ] No `global`, no Singleton (PCD601-602)
- [ ] Intent-revealing names; no Manager/Helper/utils (PCD701-702)
- [ ] Full type hints; docstring with purpose, Args, Returns, Raises
- [ ] Tested through its public interface with fakes for its Protocols
- [ ] The next likely feature is an *addition* (new class/line), not an edit

## 7. Worked example: "export reports as CSV and JSON; PDF next quarter"

```python
# Before: every new format edits this function (OCP), flag-style dispatch, I/O mixed in
def export(report, fmt, path):
    if fmt == "csv":
        ...write csv to open(path)...
    elif fmt == "json":
        ...write json to open(path)...
    else:
        raise ValueError(fmt)
```

```python
# After: Strategy + registry; I/O separated; PDF = one new class + one line
class ReportFormatter(Protocol):
    media_type: str

    def render(self, report: Report) -> bytes: ...


@dataclass(frozen=True, slots=True)
class CsvFormatter:
    media_type: str = "text/csv"

    def render(self, report: Report) -> bytes: ...


@dataclass(frozen=True, slots=True)
class JsonFormatter:
    media_type: str = "application/json"

    def render(self, report: Report) -> bytes: ...


FORMATTERS: Mapping[str, ReportFormatter] = {"csv": CsvFormatter(), "json": JsonFormatter()}


class ExportReport:
    """Renders a report in the requested format and stores it."""

    def __init__(self, formatters: Mapping[str, ReportFormatter], storage: FileStorage) -> None:
        self._formatters = formatters
        self._storage = storage

    def execute(self, report: Report, format_name: str) -> StoredFile:
        formatter = self._formatters.get(format_name)
        if formatter is None:
            raise UnsupportedFormatError(format_name, available=sorted(self._formatters))
        return self._storage.save(report.slug, formatter.render(report), formatter.media_type)
```
Each formatter is reusable on its own (e.g. by an HTTP endpoint that streams
it), testable without files, and the use case never changes when formats are
added.
