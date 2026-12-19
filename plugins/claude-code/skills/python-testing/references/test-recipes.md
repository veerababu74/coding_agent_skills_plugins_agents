# Test recipes

All recipes run on current pytest, hypothesis and FastAPI. The examples use
one small domain: a `Wallet` with a `WalletRepository` Protocol.

```python
# domain.py (the code under test)
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


class InsufficientFunds(Exception):
    """Raised when a withdrawal exceeds the balance."""


@dataclass
class Wallet:
    id: str
    balance: Decimal = Decimal("0")

    def deposit(self, amount: Decimal) -> None:
        if amount <= 0:
            raise ValueError("amount must be positive")
        self.balance += amount

    def withdraw(self, amount: Decimal) -> None:
        if amount <= 0:
            raise ValueError("amount must be positive")
        if amount > self.balance:
            raise InsufficientFunds(self.id)
        self.balance -= amount


class WalletRepository(Protocol):
    def get(self, wallet_id: str) -> Wallet | None: ...
    def save(self, wallet: Wallet) -> None: ...
```

## 1. Unit tests: rules and edges

```python
import pytest
from decimal import Decimal


def test_wallet_withdraw_reduces_balance() -> None:
    wallet = Wallet("w-1", Decimal("10.00"))

    wallet.withdraw(Decimal("2.50"))

    assert wallet.balance == Decimal("7.50")


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-1")])
def test_wallet_rejects_non_positive_amounts(amount: Decimal) -> None:
    with pytest.raises(ValueError, match="positive"):
        Wallet("w-1").deposit(amount)


def test_wallet_withdraw_more_than_balance_raises_and_keeps_balance() -> None:
    wallet = Wallet("w-1", Decimal("5"))

    with pytest.raises(InsufficientFunds, match="w-1"):
        wallet.withdraw(Decimal("5.01"))

    assert wallet.balance == Decimal("5")
```

## 2. Property-based tests (hypothesis): invariants

Use for money math, parsers, serialisation round-trips, sorting/merging.

```python
from hypothesis import given, strategies as st

money = st.decimals(min_value="0.01", max_value="1000000", places=2)


@given(start=money, amount=money)
def test_wallet_deposit_then_withdraw_restores_balance(start: Decimal, amount: Decimal) -> None:
    wallet = Wallet("w-1", start)

    wallet.deposit(amount)
    wallet.withdraw(amount)

    assert wallet.balance == start


@given(amounts=st.lists(money, max_size=20))
def test_wallet_balance_never_negative(amounts: list[Decimal]) -> None:
    wallet = Wallet("w-1", Decimal("50"))
    for amount in amounts:
        try:
            wallet.withdraw(amount)
        except InsufficientFunds:
            pass
    assert wallet.balance >= 0
```

## 3. Contract tests: every implementation of a Protocol behaves the same

Write the contract once; run it against the fake and every real adapter.
This is what keeps fakes honest and LSP intact.

```python
import pytest


class InMemoryWalletRepository:
    def __init__(self) -> None:
        self._items: dict[str, Wallet] = {}

    def get(self, wallet_id: str) -> Wallet | None:
        return self._items.get(wallet_id)

    def save(self, wallet: Wallet) -> None:
        self._items[wallet.id] = Wallet(wallet.id, wallet.balance)  # store a copy


class WalletRepositoryContract:
    """Subclass and provide ``repo``; every test runs for that implementation."""

    def test_get_missing_returns_none(self, repo: WalletRepository) -> None:
        assert repo.get("missing") is None

    def test_save_then_get_round_trips(self, repo: WalletRepository) -> None:
        repo.save(Wallet("w-1", Decimal("3")))

        assert repo.get("w-1") == Wallet("w-1", Decimal("3"))

    def test_save_overwrites(self, repo: WalletRepository) -> None:
        repo.save(Wallet("w-1", Decimal("3")))
        repo.save(Wallet("w-1", Decimal("4")))

        assert repo.get("w-1") == Wallet("w-1", Decimal("4"))


class TestInMemoryWalletRepository(WalletRepositoryContract):
    @pytest.fixture
    def repo(self) -> WalletRepository:
        return InMemoryWalletRepository()


# tests/integration/test_sql_wallet_repository.py
# @pytest.mark.integration
# class TestSqlWalletRepository(WalletRepositoryContract):
#     @pytest.fixture
#     def repo(self, db_session) -> WalletRepository:
#         return SqlWalletRepository(db_session)
```

## 4. Service tests with fakes (no mocks)

```python
class Transfer:
    def __init__(self, wallets: WalletRepository) -> None:
        self._wallets = wallets

    def execute(self, source: str, target: str, amount: Decimal) -> None:
        payer, payee = self._wallets.get(source), self._wallets.get(target)
        if payer is None or payee is None:
            raise LookupError("wallet not found")
        payer.withdraw(amount)
        payee.deposit(amount)
        self._wallets.save(payer)
        self._wallets.save(payee)


@pytest.fixture
def wallets() -> InMemoryWalletRepository:
    repo = InMemoryWalletRepository()
    repo.save(Wallet("a", Decimal("10")))
    repo.save(Wallet("b"))
    return repo


def test_transfer_moves_money(wallets: InMemoryWalletRepository) -> None:
    Transfer(wallets).execute("a", "b", Decimal("4"))

    assert wallets.get("a").balance == Decimal("6")
    assert wallets.get("b").balance == Decimal("4")


def test_transfer_with_insufficient_funds_changes_nothing(
    wallets: InMemoryWalletRepository,
) -> None:
    with pytest.raises(InsufficientFunds):
        Transfer(wallets).execute("a", "b", Decimal("11"))

    assert wallets.get("a").balance == Decimal("10")
    assert wallets.get("b").balance == Decimal("0")
```

## 5. API tests (FastAPI; Flask/DRF follow the same shape)

Build the app with the factory, override the dependency with a fake, and
assert status, body schema and error format. Current Starlette's test client
uses `httpx2` (add it as a dev dependency; plain `httpx` gives a deprecation
warning).

```python
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient


def get_wallets() -> WalletRepository:  # real wiring lives in bootstrap
    raise NotImplementedError


def create_app() -> FastAPI:
    app = FastAPI()

    @app.get("/wallets/{wallet_id}")
    def read_wallet(
        wallet_id: str, wallets: WalletRepository = Depends(get_wallets)
    ) -> dict[str, str]:
        wallet = wallets.get(wallet_id)
        if wallet is None:
            raise HTTPException(status_code=404, detail="wallet not found")
        return {"id": wallet.id, "balance": str(wallet.balance)}

    return app


@pytest.fixture
def client(wallets: InMemoryWalletRepository) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_wallets] = lambda: wallets
    return TestClient(app)


def test_get_wallet_returns_balance(client: TestClient) -> None:
    response = client.get("/wallets/a")

    assert response.status_code == 200
    assert response.json() == {"id": "a", "balance": "10"}


def test_get_unknown_wallet_is_404(client: TestClient) -> None:
    assert client.get("/wallets/nope").status_code == 404
```

Also test: 401 without credentials, 404 (not 403) for another user's
object, 422 for invalid or unknown fields, `Location` on 201, and the
problem+json body shape. Flask: `app.test_client()`; DRF: `APIClient`.

## 6. Integration tests against real infrastructure

```python
# pyproject.toml
# [tool.pytest.ini_options]
# markers = ["integration: needs Docker or external services"]
# addopts = "-m 'not integration'"      # fast default; CI runs: pytest -m integration


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    from testcontainers.postgres import PostgresContainer  # look up the current version first

    with PostgresContainer("postgres:17-alpine") as postgres:  # pin the image you deploy
        yield postgres.get_connection_url()
```

Each test runs in a transaction that is rolled back, or on a fresh schema.
HTTP clients: record/replay with `respx` (httpx) or `responses`
(requests); never call real third-party APIs from tests.

## 7. Regression test for a bug

```python
def test_wallet_withdraw_exact_balance_is_allowed() -> None:
    """Regression: withdrawing the full balance used to raise InsufficientFunds."""
    wallet = Wallet("w-1", Decimal("5"))

    wallet.withdraw(Decimal("5"))

    assert wallet.balance == Decimal("0")
```

Write it first, watch it fail, then fix the code.

## 8. Mutation testing (critical modules)

```toml
# pyproject.toml
[tool.mutmut]
paths_to_mutate = ["src/<package>/domain/"]
```

Run `uv run mutmut run`, then `uv run mutmut results`. Each surviving
mutant is an assertion you're missing. Run it on domain code, not on everything.
