from decimal import Decimal

import pytest

from order_pricing.domain.discounts import (
    BulkDiscount,
    FixedAmountDiscount,
    NoDiscount,
    PercentageDiscount,
    available_discounts,
    create_discount_policy,
)
from order_pricing.domain.errors import InvalidDiscountError, UnknownDiscountError
from tests.conftest import line

LINES = (line(sku="BOOK", price="20.00", quantity=2), line(sku="PEN", price="1.00", quantity=10))


@pytest.mark.parametrize(
    ("policy", "expected"),
    [
        (NoDiscount(), "0.00"),
        (PercentageDiscount(percent=Decimal(10)), "5.00"),
        (FixedAmountDiscount(amount=Decimal("7.5")), "7.50"),
        (FixedAmountDiscount(amount=Decimal(999)), "50.00"),
        (BulkDiscount(min_quantity=10, percent=Decimal(50)), "5.00"),
    ],
)
def test_discount_policies_compute_expected_amount(
    policy: NoDiscount | PercentageDiscount | FixedAmountDiscount | BulkDiscount, expected: str
) -> None:
    assert policy.discount_for(LINES) == Decimal(expected)


@pytest.mark.parametrize(
    "build",
    [
        lambda: PercentageDiscount(percent=Decimal(101)),
        lambda: FixedAmountDiscount(amount=Decimal(-1)),
        lambda: BulkDiscount(min_quantity=0, percent=Decimal(10)),
        lambda: BulkDiscount(min_quantity=1, percent=Decimal(-1)),
    ],
)
def test_discount_policies_reject_invalid_configuration(build: object) -> None:
    with pytest.raises(InvalidDiscountError):
        build()  # type: ignore[operator]


def test_factory_builds_registered_policy_from_params() -> None:
    policy = create_discount_policy("bulk", {"min_quantity": "10", "percent": "20"})

    assert policy == BulkDiscount(min_quantity=10, percent=Decimal(20))


def test_factory_defaults_to_empty_params() -> None:
    assert create_discount_policy("none") == NoDiscount()


def test_factory_rejects_unknown_kind() -> None:
    with pytest.raises(UnknownDiscountError, match="loyalty"):
        create_discount_policy("loyalty")


@pytest.mark.parametrize(
    ("kind", "params", "message"),
    [
        ("percentage", {}, "Missing parameter 'percent'"),
        ("fixed", {"amount": "abc"}, "must be a number"),
        ("bulk", {"min_quantity": "2.5", "percent": "5"}, "whole number"),
    ],
)
def test_factory_rejects_bad_params(kind: str, params: dict[str, str], message: str) -> None:
    with pytest.raises(InvalidDiscountError, match=message):
        create_discount_policy(kind, params)


def test_available_discounts_lists_registry_sorted() -> None:
    assert available_discounts() == ("bulk", "fixed", "none", "percentage")
