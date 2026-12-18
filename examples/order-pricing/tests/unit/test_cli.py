import argparse
from decimal import Decimal
from pathlib import Path

import pytest

from order_pricing.interfaces.cli import (
    EXIT_FAILURE,
    EXIT_INVALID_INPUT,
    EXIT_OK,
    main,
    parse_line,
    parse_param,
)


@pytest.fixture(autouse=True)
def in_memory_orders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("APP_ORDERS_FILE", raising=False)


def test_parse_line_reads_sku_price_and_quantity() -> None:
    line = parse_line("BOOK:12.50:2")

    assert (line.sku, line.unit_price, line.quantity) == ("BOOK", Decimal("12.50"), 2)


@pytest.mark.parametrize("raw", ["BOOK:12.50", "BOOK:abc:2", "BOOK:1.00:x"])
def test_parse_line_rejects_malformed_input(raw: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError, match="BOOK"):
        parse_line(raw)


def test_parse_param_splits_key_and_value() -> None:
    assert parse_param("percent=20") == ("percent", "20")


@pytest.mark.parametrize("raw", ["percent", "=20"])
def test_parse_param_rejects_missing_key_or_separator(raw: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError, match="key=value"):
        parse_param(raw)


def test_main_prints_priced_order(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(
        ["--customer", "c-1", "--line", "PEN:1.20:10", "--discount", "bulk",
         "--param", "min_quantity=10", "--param", "percent=20"]
    )  # fmt: skip

    assert exit_code == EXIT_OK
    assert "subtotal 12.00 - discount 2.40 = total 9.60" in capsys.readouterr().out


def test_main_reports_business_rule_violation(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["--customer", "c-1", "--line", "PEN:1.20:0"])

    assert exit_code == EXIT_INVALID_INPUT
    assert capsys.readouterr().err.startswith("error: ")


def test_main_returns_failure_when_storage_is_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("APP_ORDERS_FILE", str(tmp_path))  # a directory: cannot be read as JSON

    assert main(["--customer", "c-1", "--line", "PEN:1.20:1"]) == EXIT_FAILURE
