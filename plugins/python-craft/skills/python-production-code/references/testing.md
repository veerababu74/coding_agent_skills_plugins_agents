# Testing Strategy

## Shape
- **Unit (most):** domain and application layers with in-memory fakes. Milliseconds each,
  no network, no disk.
- **Integration (some):** each infrastructure adapter against the real thing
  (Postgres in Docker/testcontainers, HTTP with `respx`/`responses`).
- **End-to-end (few):** the happy path through the real entry point.

## Rules
- One behaviour per test. Name: `test_<unit>_<behaviour>_<condition>`, e.g.
  `test_checkout_applies_percentage_discount_when_code_valid`.
- Arrange / Act / Assert, separated by blank lines.
- **Fakes over mocks.** An `InMemoryOrderRepository` that really stores
  things tests behaviour; `Mock()` with `assert_called_with` tests
  implementation and breaks on refactors. Use mocks only for verifying an
  outbound side effect you can't observe otherwise.
- No `patch()` of your own code: if you need it, the dependency should have
  been injected.
- Inject a `FixedClock` instead of freezing time globally.
- Test the public behaviour, not private methods.
- `pytest.mark.parametrize` for input tables; `pytest.raises(SpecificError, match=...)`
  for failures.
- Fixtures in `conftest.py` build objects; keep them small and explicit.
- Deterministic: no sleeps, no order dependence, seeded randomness.
- Property-based tests (`hypothesis`) for parsers, money math, invariants.

## Example

```python
@pytest.fixture
def orders() -> InMemoryOrderRepository:
    return InMemoryOrderRepository()


def test_place_order_stores_order_with_discounted_total(orders: InMemoryOrderRepository) -> None:
    service = PlaceOrder(orders=orders, pricing=PercentageDiscount(Decimal("10")))
    command = PlaceOrderCommand(customer_id="c-1", lines=[line("book", "20.00", qty=2)])

    order_id = service.execute(command)

    assert orders.get(order_id).total == Decimal("36.00")


def test_place_order_rejects_empty_order(orders: InMemoryOrderRepository) -> None:
    service = PlaceOrder(orders=orders, pricing=NoDiscount())

    with pytest.raises(EmptyOrderError):
        service.execute(PlaceOrderCommand(customer_id="c-1", lines=[]))
```

## Coverage
Aim for 90%+ on `domain` and `application`; enforce a floor in CI
(`--cov-fail-under=85`). Coverage is a floor, not a goal: every bug fix starts
with a failing test.
