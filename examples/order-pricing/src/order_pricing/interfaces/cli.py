"""Command-line entry point: parse input, call the application, format output.

Example:
    order-pricing --customer c-42 --line BOOK:12.50:2 --line PEN:1.20:10 \
        --discount bulk --param min_quantity=10 --param percent=20
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from order_pricing.application.commands import OrderLineInput, PlaceOrderCommand
from order_pricing.bootstrap import build_container, configure_logging
from order_pricing.domain.discounts import available_discounts
from order_pricing.domain.errors import AppError, DomainError

logger = logging.getLogger(__name__)

EXIT_OK = 0
EXIT_INVALID_INPUT = 2
EXIT_FAILURE = 1
LINE_PARTS = 3


def parse_line(raw: str) -> OrderLineInput:
    """Parse ``SKU:PRICE:QTY``."""
    parts = raw.split(":")
    if len(parts) != LINE_PARTS:
        raise argparse.ArgumentTypeError(f"expected SKU:PRICE:QTY, got {raw!r}")
    sku, price, quantity = parts
    try:
        return OrderLineInput(sku=sku, unit_price=Decimal(price), quantity=int(quantity))
    except (InvalidOperation, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"invalid price or quantity in {raw!r}") from exc


def parse_param(raw: str) -> tuple[str, str]:
    """Parse ``key=value``."""
    key, separator, value = raw.partition("=")
    if not separator or not key:
        raise argparse.ArgumentTypeError(f"expected key=value, got {raw!r}")
    return key, value


def build_parser() -> argparse.ArgumentParser:
    """Define the CLI arguments."""
    parser = argparse.ArgumentParser(description="Price and place an order.")
    parser.add_argument("--customer", required=True, help="customer id")
    parser.add_argument("--line", type=parse_line, action="append", required=True)
    parser.add_argument("--discount", default="none", choices=available_discounts())
    parser.add_argument("--param", type=parse_param, action="append", default=[])
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    container = build_container()
    configure_logging(container.settings)
    command = PlaceOrderCommand(
        customer_id=args.customer,
        lines=tuple(args.line),
        discount_kind=args.discount,
        discount_params=dict(args.param),
    )
    try:
        order = container.place_order.execute(command)
    except DomainError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_INVALID_INPUT
    except AppError:
        logger.exception("failed to place order")
        return EXIT_FAILURE
    totals = order.totals
    sys.stdout.write(
        f"order {order.id}: subtotal {totals.subtotal} - discount {totals.discount}"
        f" = total {totals.total}\n"
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
