"""Production logging setup: structured JSON or readable console output.

Drop this module into any project (stdlib only, Python 3.12+). It provides:

* ``configure_logging`` - one call at startup configures the root logger.
* ``log_context`` - binds fields (request_id, user_id, job_id...) to every log
  record emitted inside the ``with`` block, including across ``await``.
* ``JsonFormatter`` - one JSON object per line for log aggregators.
* ``RedactingFilter`` - masks secrets so they never reach the logs.

Usage::

    configure_logging(level="INFO", json_output=True, service="orders-api")
    logger = logging.getLogger(__name__)

    with log_context(request_id="7f3c..."):
        logger.info("order placed", extra={"order_id": order.id})
"""

import json
import logging
import logging.config
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

REDACTED = "***"

# Extra-field names whose values are always masked (matched case-insensitively).
SENSITIVE_KEYS = frozenset(
    {"password", "passwd", "secret", "token", "access_token", "refresh_token",
     "api_key", "apikey", "authorization", "cookie", "set-cookie", "credit_card", "ssn"}
)  # fmt: skip

# Secrets embedded in free-text messages, e.g. "Authorization: Bearer abc.def".
_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"),
    re.compile(r"(?i)((?:password|secret|token|api_key)\s*[=:]\s*)[^\s,;]+"),
)

# Attributes every LogRecord has; anything else on a record came from ``extra=``.
_STANDARD_ATTRS = frozenset(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",  # uvicorn's ANSI-coloured duplicate of ``message``
}

_context: ContextVar[Mapping[str, object] | None] = ContextVar("log_context", default=None)


def current_context() -> Mapping[str, object]:
    """Return the fields bound by the enclosing ``log_context`` blocks."""
    return _context.get() or {}


@contextmanager
def log_context(**fields: object) -> Iterator[None]:
    """Attach ``fields`` to every record logged inside the block.

    Nested blocks merge with (and may override) outer fields. Built on
    ``contextvars``, so it is safe with threads and asyncio tasks.
    """
    token = _context.set({**current_context(), **fields})
    try:
        yield
    finally:
        _context.reset(token)


def extra_fields(record: logging.LogRecord) -> dict[str, Any]:
    """Return the custom fields attached to ``record`` via ``extra`` or context."""
    return {k: v for k, v in vars(record).items() if k not in _STANDARD_ATTRS}


class ContextFilter(logging.Filter):
    """Copies static fields (e.g. service name) and ``log_context`` fields onto records."""

    def __init__(self, static_fields: Mapping[str, Any] | None = None) -> None:
        """Remember fields that are added to every record, such as ``service``."""
        super().__init__()
        self._static_fields = dict(static_fields or {})

    def filter(self, record: logging.LogRecord) -> bool:
        """Enrich the record; never drops it."""
        for key, value in {**self._static_fields, **current_context()}.items():
            # Explicit ``extra=`` values win over context values.
            if not hasattr(record, key):
                setattr(record, key, value)
        return True


class RedactingFilter(logging.Filter):
    """Masks sensitive extra fields and secret-looking substrings in messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact in place; never drops the record."""
        for key in extra_fields(record):
            if key.lower() in SENSITIVE_KEYS:
                setattr(record, key, REDACTED)
        message = record.getMessage()
        redacted = redact_text(message)
        if redacted != message:
            # Freeze the redacted text so formatters don't re-interpolate args.
            record.msg, record.args = redacted, None
        return True


def redact_text(text: str) -> str:
    """Replace secret values in ``text`` with ``REDACTED``."""
    for pattern in _SENSITIVE_PATTERNS:
        text = pattern.sub(rf"\g<1>{REDACTED}", text)
    return text


class JsonFormatter(logging.Formatter):
    """Renders each record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialise the record, its extra fields and any exception."""
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **extra_fields(record),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class ConsoleFormatter(logging.Formatter):
    """Human-friendly format for local development: ``... message key=value``."""

    def __init__(self) -> None:
        """Use a compact timestamp/level/logger prefix."""
        super().__init__("%(asctime)s %(levelname)-8s %(name)s: %(message)s", "%H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        """Append extra fields as ``key=value`` pairs."""
        line = super().format(record)
        fields = " ".join(f"{k}={v}" for k, v in sorted(extra_fields(record).items()))
        return f"{line} {fields}" if fields else line


def configure_logging(
    *,
    level: str = "INFO",
    json_output: bool = True,
    service: str | None = None,
    quiet_loggers: Mapping[str, str] | None = None,
) -> None:
    """Configure the root logger once, at process start-up.

    Args:
        level: Minimum level for application logs (``DEBUG``...``CRITICAL``).
        json_output: JSON lines for production; readable text for development.
        service: Added to every record as ``service`` to tell services apart.
        quiet_loggers: Per-logger level overrides for noisy libraries,
            e.g. ``{"uvicorn.access": "WARNING"}``.
    """
    static_fields = {"service": service} if service else {}
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {
                "context": {"()": ContextFilter, "static_fields": static_fields},
                "redact": {"()": RedactingFilter},
            },
            "formatters": {
                "default": {"()": JsonFormatter if json_output else ConsoleFormatter},
            },
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "default",
                    "filters": ["context", "redact"],
                },
            },
            "root": {"level": level.upper(), "handlers": ["stdout"]},
            "loggers": {
                name: {"level": lvl.upper()} for name, lvl in (quiet_loggers or {}).items()
            },
        }
    )
