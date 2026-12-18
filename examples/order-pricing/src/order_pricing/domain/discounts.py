"""Discount policies (Strategy pattern) and their registry (Factory pattern).

To add a discount: write a class satisfying ``DiscountPolicy`` and register a
builder in ``_BUILDERS``. Nothing else changes (Open/Closed principle).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Protocol

from order_pricing.domain.errors import InvalidDiscountError, UnknownDiscountError
from order_pricing.domain.models import ZERO, OrderLine, subtotal_of, to_money

MAX_PERCENT = Decimal(100)


class DiscountPolicy(Protocol):
    """Strategy: computes the discount for a set of order lines."""

    @property
    def name(self) -> str:
        """Stable identifier stored with the order."""
        ...

    def discount_for(self, lines: tuple[OrderLine, ...]) -> Decimal:
        """Return the discount amount (>= 0) for the given lines."""
        ...


@dataclass(frozen=True, slots=True)
class NoDiscount:
    """Default policy: full price."""

    name: str = "none"

    def discount_for(self, lines: tuple[OrderLine, ...]) -> Decimal:  # noqa: ARG002
        """Always zero."""
        return ZERO


@dataclass(frozen=True, slots=True)
class PercentageDiscount:
    """A percentage off the whole order."""

    percent: Decimal
    name: str = "percentage"

    def __post_init__(self) -> None:
        """Reject percentages outside 0-100."""
        if not ZERO <= self.percent <= MAX_PERCENT:
            raise InvalidDiscountError(f"Percent must be between 0 and 100, got {self.percent}")

    def discount_for(self, lines: tuple[OrderLine, ...]) -> Decimal:
        """Percentage of the subtotal, rounded to cents."""
        return to_money(subtotal_of(lines) * self.percent / MAX_PERCENT)


@dataclass(frozen=True, slots=True)
class FixedAmountDiscount:
    """A fixed amount off, capped at the subtotal."""

    amount: Decimal
    name: str = "fixed"

    def __post_init__(self) -> None:
        """Reject negative amounts."""
        if self.amount < 0:
            raise InvalidDiscountError(f"Amount must be >= 0, got {self.amount}")

    def discount_for(self, lines: tuple[OrderLine, ...]) -> Decimal:
        """The fixed amount, never more than the subtotal."""
        return min(to_money(self.amount), subtotal_of(lines))


@dataclass(frozen=True, slots=True)
class BulkDiscount:
    """A percentage off lines whose quantity reaches a threshold."""

    min_quantity: int
    percent: Decimal
    name: str = "bulk"

    def __post_init__(self) -> None:
        """Validate threshold and percentage."""
        if self.min_quantity < 1:
            raise InvalidDiscountError("min_quantity must be >= 1")
        if not ZERO <= self.percent <= MAX_PERCENT:
            raise InvalidDiscountError(f"Percent must be between 0 and 100, got {self.percent}")

    def discount_for(self, lines: tuple[OrderLine, ...]) -> Decimal:
        """Discount only the qualifying lines."""
        qualifying = tuple(line for line in lines if line.quantity >= self.min_quantity)
        return to_money(subtotal_of(qualifying) * self.percent / MAX_PERCENT)


# ----------------------------------------------------------------- factory

DiscountBuilder = Callable[[Mapping[str, str]], DiscountPolicy]


def _decimal_param(params: Mapping[str, str], key: str) -> Decimal:
    try:
        return Decimal(params[key])
    except KeyError:
        raise InvalidDiscountError(f"Missing parameter {key!r}") from None
    except InvalidOperation:
        raise InvalidDiscountError(f"Parameter {key!r} must be a number") from None


def _int_param(params: Mapping[str, str], key: str) -> int:
    value = _decimal_param(params, key)
    if value != value.to_integral_value():
        raise InvalidDiscountError(f"Parameter {key!r} must be a whole number")
    return int(value)


_BUILDERS: Mapping[str, DiscountBuilder] = {
    "none": lambda _params: NoDiscount(),
    "percentage": lambda p: PercentageDiscount(percent=_decimal_param(p, "percent")),
    "fixed": lambda p: FixedAmountDiscount(amount=_decimal_param(p, "amount")),
    "bulk": lambda p: BulkDiscount(
        min_quantity=_int_param(p, "min_quantity"),
        percent=_decimal_param(p, "percent"),
    ),
}


def available_discounts() -> tuple[str, ...]:
    """Names accepted by ``create_discount_policy``."""
    return tuple(sorted(_BUILDERS))


def create_discount_policy(kind: str, params: Mapping[str, str] | None = None) -> DiscountPolicy:
    """Build a discount policy from configuration or user input.

    Raises:
        UnknownDiscountError: ``kind`` is not registered.
        InvalidDiscountError: parameters are missing or invalid.
    """
    try:
        builder = _BUILDERS[kind]
    except KeyError:
        raise UnknownDiscountError(kind) from None
    return builder(params or {})
