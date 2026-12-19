"""Order repository adapters (Repository pattern)."""

import json
import logging
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from order_pricing.domain.errors import InfrastructureError, OrderNotFoundError
from order_pricing.domain.models import CustomerId, Order, OrderId, OrderLine, PricedTotals

logger = logging.getLogger(__name__)


class InMemoryOrderRepository:
    """Process-local storage. Used in tests and for quick demos."""

    def __init__(self) -> None:
        """Start empty."""
        self._orders: dict[OrderId, Order] = {}

    def add(self, order: Order) -> None:
        """Store the order."""
        self._orders[order.id] = order

    def get(self, order_id: OrderId) -> Order:
        """Return the order or raise ``OrderNotFoundError``."""
        try:
            return self._orders[order_id]
        except KeyError:
            raise OrderNotFoundError(order_id) from None

    def list_all(self) -> Iterator[Order]:
        """Iterate over stored orders, oldest first."""
        yield from sorted(self._orders.values(), key=_age)


class JsonFileOrderRepository:
    """Stores orders in a JSON file. Swap for a SQL adapter without touching other layers."""

    def __init__(self, path: Path) -> None:
        """Use ``path`` as the backing file; it is created on first write."""
        self._path = path

    def add(self, order: Order) -> None:
        """Append the order and rewrite the file atomically."""
        records = self._load()
        records[order.id] = _serialize(order)
        self._save(records)

    def get(self, order_id: OrderId) -> Order:
        """Return the order or raise ``OrderNotFoundError``."""
        record = self._load().get(order_id)
        if record is None:
            raise OrderNotFoundError(order_id)
        return _deserialize(record)

    def list_all(self) -> Iterator[Order]:
        """Iterate over stored orders, oldest first."""
        yield from sorted((_deserialize(record) for record in self._load().values()), key=_age)

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self._path.exists():
            return {}
        try:
            data: dict[str, dict[str, Any]] = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise InfrastructureError(f"Cannot read orders from {self._path}") from exc
        return data

    def _save(self, records: dict[str, dict[str, Any]]) -> None:
        tmp_path = self._path.with_suffix(".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
            tmp_path.replace(self._path)
        except OSError as exc:
            raise InfrastructureError(f"Cannot write orders to {self._path}") from exc


# Mapping between domain objects and storage records lives in the adapter,
# so the domain never knows how it is persisted. ``Any`` is confined to JSON.


def _age(order: Order) -> tuple[datetime, str]:
    """Sort key shared by the adapters: oldest first, ``id`` breaks ties."""
    return order.placed_at, order.id


def _serialize(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "customer_id": order.customer_id,
        "placed_at": order.placed_at.isoformat(),
        "discount_name": order.discount_name,
        "subtotal": str(order.totals.subtotal),
        "discount": str(order.totals.discount),
        "lines": [
            {"sku": line.sku, "unit_price": str(line.unit_price), "quantity": line.quantity}
            for line in order.lines
        ],
    }


def _deserialize(record: dict[str, Any]) -> Order:
    return Order(
        id=OrderId(record["id"]),
        customer_id=CustomerId(record["customer_id"]),
        placed_at=datetime.fromisoformat(record["placed_at"]),
        discount_name=record["discount_name"],
        totals=PricedTotals(
            subtotal=Decimal(record["subtotal"]), discount=Decimal(record["discount"])
        ),
        lines=tuple(
            OrderLine(
                sku=line["sku"], unit_price=Decimal(line["unit_price"]), quantity=line["quantity"]
            )
            for line in record["lines"]
        ),
    )
