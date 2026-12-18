import io
import json
import logging
from collections.abc import Iterator

import pytest

from order_pricing.logging_config import (
    REDACTED,
    ConsoleFormatter,
    ContextFilter,
    JsonFormatter,
    RedactingFilter,
    configure_logging,
    current_context,
    log_context,
)


@pytest.fixture
def stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    handler = logging.StreamHandler(buffer)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(ContextFilter({"service": "test-svc"}))
    handler.addFilter(RedactingFilter())
    logger = logging.getLogger("test.logging")
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    yield buffer
    logger.removeHandler(handler)


def last_record(stream: io.StringIO) -> dict[str, object]:
    record: dict[str, object] = json.loads(stream.getvalue().strip().splitlines()[-1])
    return record


def test_json_formatter_includes_extras_static_and_context_fields(stream: io.StringIO) -> None:
    with log_context(request_id="r-1"):
        logging.getLogger("test.logging").info("order placed", extra={"order_id": "o-1"})

    record = last_record(stream)
    assert record["message"] == "order placed"
    assert record["level"] == "INFO"
    assert record["order_id"] == "o-1"
    assert record["request_id"] == "r-1"
    assert record["service"] == "test-svc"


def test_log_context_nests_and_restores() -> None:
    with log_context(request_id="outer"), log_context(user_id="u-1"):
        assert current_context() == {"request_id": "outer", "user_id": "u-1"}

    assert current_context() == {}


def test_redacts_sensitive_extra_fields_and_message_secrets(stream: io.StringIO) -> None:
    logging.getLogger("test.logging").warning(
        "calling api with Authorization: Bearer abc.def and token=xyz",
        extra={"password": "hunter2", "user_id": "u-1"},
    )

    record = last_record(stream)
    assert record["password"] == REDACTED
    assert record["user_id"] == "u-1"
    assert "abc.def" not in str(record["message"])
    assert "xyz" not in str(record["message"])


def test_json_formatter_includes_exception_traceback(stream: io.StringIO) -> None:
    logger = logging.getLogger("test.logging")
    try:
        raise ValueError("boom")
    except ValueError:
        logger.exception("failed")

    assert "ValueError: boom" in str(last_record(stream)["exception"])


def test_console_formatter_appends_key_values() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello", None, None)
    record.order_id = "o-1"

    assert ConsoleFormatter().format(record).endswith("hello order_id=o-1")


def test_configure_logging_sets_levels() -> None:
    configure_logging(level="warning", json_output=False, quiet_loggers={"noisy": "error"})

    assert logging.getLogger().level == logging.WARNING
    assert logging.getLogger("noisy").level == logging.ERROR
    configure_logging(level="INFO")
