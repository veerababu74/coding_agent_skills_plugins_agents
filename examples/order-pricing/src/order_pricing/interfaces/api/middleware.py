"""Request context middleware: request id, access log, last-resort error handling."""

import logging
import time
from http import HTTPStatus
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import RequestResponseEndpoint

from order_pricing.interfaces.api.errors import problem_response
from order_pricing.logging_config import log_context

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
MAX_REQUEST_ID_LENGTH = 128


def _request_id_from(request: Request) -> str:
    """Reuse the caller's id (for cross-service tracing) if sane, else generate one."""
    incoming = request.headers.get(REQUEST_ID_HEADER, "")
    if incoming and len(incoming) <= MAX_REQUEST_ID_LENGTH and incoming.isprintable():
        return incoming
    return uuid4().hex


async def request_context_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Bind ``request_id`` to all logs, emit one access log line, echo the id back."""
    request_id = _request_id_from(request)
    started = time.perf_counter()
    with log_context(request_id=request_id):
        try:
            response = await call_next(request)
        except Exception:
            # Last resort: anything unhandled becomes a generic 500. Logged here,
            # inside the context, so the traceback carries the request id.
            logger.exception("unhandled error")
            response = problem_response(
                request, status=HTTPStatus.INTERNAL_SERVER_ERROR, slug="internal"
            )
        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


def register_middleware(app: FastAPI) -> None:
    """Install middleware on ``app``."""
    app.middleware("http")(request_context_middleware)
