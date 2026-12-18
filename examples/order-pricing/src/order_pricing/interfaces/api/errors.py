"""Single place that maps errors to HTTP problem-details responses (RFC 9457)."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from order_pricing.domain.errors import AppError, DomainError, OrderNotFoundError
from order_pricing.interfaces.api.schemas import FieldError, Problem
from order_pricing.logging_config import current_context

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_BASE_URI = "https://errors.order-pricing.example/"

# Most specific first: the first matching entry wins.
DOMAIN_ERROR_STATUS: tuple[tuple[type[AppError], HTTPStatus, str], ...] = (
    (OrderNotFoundError, HTTPStatus.NOT_FOUND, "order-not-found"),
    (DomainError, HTTPStatus.UNPROCESSABLE_ENTITY, "business-rule-violation"),
)


def _as_optional_str(value: object) -> str | None:
    return None if value is None else str(value)


def problem_response(
    request: Request,
    *,
    status: HTTPStatus,
    slug: str,
    detail: str | None = None,
    errors: list[FieldError] | None = None,
) -> JSONResponse:
    """Build a problem-details response that carries the current request id."""
    body = Problem(
        type=f"{PROBLEM_BASE_URI}{slug}",
        title=status.phrase,
        status=status.value,
        detail=detail,
        instance=request.url.path,
        request_id=_as_optional_str(current_context().get("request_id")),
        errors=errors,
    )
    return JSONResponse(
        body.model_dump(mode="json", exclude_none=True),
        status_code=status.value,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def register_error_handlers(app: FastAPI) -> None:
    """Install all error handlers on ``app``."""

    @app.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        for error_type, status, slug in DOMAIN_ERROR_STATUS:
            if isinstance(exc, error_type):
                # Client mistakes are expected: INFO without a traceback.
                logger.info("request rejected", extra={"error": type(exc).__name__})
                return problem_response(request, status=status, slug=slug, detail=str(exc))
        logger.error("application error", exc_info=exc)
        return problem_response(request, status=HTTPStatus.INTERNAL_SERVER_ERROR, slug="internal")

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            FieldError(field=".".join(str(part) for part in error["loc"]), message=error["msg"])
            for error in exc.errors()
        ]
        return problem_response(
            request,
            status=HTTPStatus.UNPROCESSABLE_ENTITY,
            slug="validation-error",
            detail="The request has invalid fields.",
            errors=errors,
        )

    @app.exception_handler(StarletteHTTPException)
    def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        status = HTTPStatus(exc.status_code)
        slug = status.phrase.lower().replace(" ", "-")
        return problem_response(request, status=status, slug=slug, detail=exc.detail)
