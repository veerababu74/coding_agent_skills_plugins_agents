"""``ticket-triage``: triage one ticket from the command line and print JSON."""

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import asdict

from pydantic import ValidationError

from ticket_triage.bootstrap import build_use_case
from ticket_triage.config import Settings
from ticket_triage.domain.models import Ticket, TicketId

EXIT_OK = 0
EXIT_USAGE = 2


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Command-line options."""
    parser = argparse.ArgumentParser(prog="ticket-triage", description=__doc__)
    parser.add_argument("--subject", default="")
    parser.add_argument("--body", default="")
    parser.add_argument("--customer", default="anonymous")
    parser.add_argument("--id", default="cli-1", help="ticket id (also the checkpoint thread)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the use case once; settings come from ``TRIAGE_*`` variables."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    args = parse_args(argv)
    try:
        settings = Settings()
        ticket = Ticket(TicketId(args.id), args.customer, args.subject, args.body)
    except (ValidationError, ValueError) as exc:
        sys.stderr.write(f"ticket-triage: {exc}\n")
        return EXIT_USAGE
    triage = asyncio.run(build_use_case(settings)(ticket))
    sys.stdout.write(json.dumps(asdict(triage), indent=2) + "\n")
    return EXIT_OK
