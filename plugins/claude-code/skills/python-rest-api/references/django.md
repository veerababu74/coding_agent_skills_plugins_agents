# Django + Django REST Framework

Django pushes you toward "fat models" and logic in views and serializers.
For maintainable, scalable APIs, use the **service layer** convention:
views and serializers handle HTTP and validation; **services** (write use
cases) and **selectors** (read queries) hold business logic; models are
persistence with simple invariants.

## Layout (per Django app = per bounded feature)

```
orders/
├── models.py          # persistence; constraints; no business workflows
├── services.py        # write use cases: place_order(...), cancel_order(...)
├── selectors.py       # read queries: order_get(...), order_list(...)
├── api/
│   ├── serializers.py # input/output serializers (separate classes)
│   ├── views.py       # thin APIView/ViewSet classes
│   └── urls.py
├── exceptions.py      # domain errors (subclass your AppError)
├── admin.py
└── tests/
    ├── test_services.py
    └── test_api.py
config/
├── settings/{base,dev,prod}.py   # env-driven via django-environ / pydantic-settings
├── exception_handler.py          # domain errors -> problem+json
└── middleware.py                 # request id + log context
```

For a framework-free core (as in the kit's clean-architecture template),
`services.py` can delegate to `application/` use cases, with repositories
implemented on the Django ORM in `infrastructure/`. For typical CRUD-heavy
Django projects, services + selectors are enough.

## Services and selectors

```python
# orders/services.py
@transaction.atomic
def order_place(
    *, customer: Customer, lines: Sequence[LineData], discount: DiscountPolicy
) -> Order:
    """Price and persist an order atomically.

    Raises:
        EmptyOrderError: ``lines`` is empty.
    """
    if not lines:
        raise EmptyOrderError
    order = Order.objects.create(customer=customer, discount_name=discount.name)
    OrderLine.objects.bulk_create(
        [
            OrderLine(order=order, sku=l.sku, unit_price=l.unit_price, quantity=l.quantity)
            for l in lines
        ]
    )
    order.recalculate_totals(discount)
    transaction.on_commit(lambda: order_placed.send(sender=Order, order_id=order.id))
    return order


# orders/selectors.py
def order_list(*, user: User, status: str | None = None) -> QuerySet[Order]:
    """Orders visible to ``user`` (object-level authorisation lives here)."""
    qs = Order.objects.filter(customer__owner=user).prefetch_related("lines")
    return qs.filter(status=status) if status else qs
```
- Keyword-only arguments; type hints (`django-stubs`,
  `djangorestframework-stubs` for mypy).
- Side effects after commit with `transaction.on_commit` (emails, events,
  Celery tasks).
- Selectors scope every query to the requesting user (prevents BOLA) and
  eager-load to avoid N+1.

## Separate input and output serializers

```python
class OrderCreateInput(serializers.Serializer):
    customer_id = serializers.CharField(max_length=64)
    lines = LineInput(many=True, allow_empty=False, max_length=100)
    discount = DiscountInput(required=False)

    def to_internal_value(self, data):  # reject unknown fields
        unknown = set(data) - set(self.fields)
        if unknown:
            raise serializers.ValidationError({f: "Unknown field." for f in unknown})
        return super().to_internal_value(data)


class OrderOutput(serializers.ModelSerializer):
    total = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=True)

    class Meta:
        model = Order
        fields = ("id", "customer_id", "status", "total", "created_at")
        read_only_fields = fields
```
Never use `fields = "__all__"`. Never put business logic in `create()` or
`update()` of a serializer; call a service.

## Thin views

```python
class OrderListCreateApi(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=OrderCreateInput, responses={201: OrderOutput})
    def post(self, request: Request) -> Response:
        """Place an order for the authenticated customer."""
        data = validate(OrderCreateInput, request.data)
        order = order_place(customer=request.user.customer, **data)
        return Response(
            OrderOutput(order).data,
            status=status.HTTP_201_CREATED,
            headers={"Location": reverse("orders:detail", args=[order.id])},
        )

    def get(self, request: Request) -> Response:
        """List the caller's orders (cursor-paginated)."""
        paginator = OrderCursorPagination()
        page = paginator.paginate_queryset(order_list(user=request.user), request, view=self)
        return paginator.get_paginated_response(OrderOutput(page, many=True).data)
```
`ViewSet`s are fine for pure CRUD; switch to `APIView` per use case as soon
as behaviour diverges.

## Errors: custom exception handler -> problem+json

```python
# config/exception_handler.py
from http import HTTPStatus
from typing import Any

from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from config.logging_config import current_context
from orders.exceptions import DomainError, NotFoundError

PROBLEM_BASE_URI = "https://errors.example.com/"
DOMAIN_ERROR_STATUS = (  # most specific first
    (NotFoundError, HTTPStatus.NOT_FOUND, "not-found"),
    (DomainError, HTTPStatus.UNPROCESSABLE_ENTITY, "business-rule-violation"),
)


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Render domain and DRF errors as RFC 9457 problem details."""
    request: Request = context["request"]
    for error_type, status, slug in DOMAIN_ERROR_STATUS:
        if isinstance(exc, error_type):
            return _problem(request, status, slug, detail=str(exc))
    response = drf_exception_handler(exc, context)  # NotAuthenticated, PermissionDenied, Http404...
    if response is None:
        return None  # unexpected: Django logs it and returns a plain 500 (DEBUG=False)
    status = HTTPStatus(response.status_code)
    if isinstance(exc, ValidationError):
        return _problem(
            request,
            status,
            "validation-error",
            detail="Invalid fields.",
            errors=_flatten(response.data),
        )
    detail = response.data.get("detail") if isinstance(response.data, dict) else None
    problem = _problem(
        request,
        status,
        status.phrase.lower().replace(" ", "-"),
        detail=str(detail) if detail else None,
    )
    for header in ("WWW-Authenticate", "Retry-After"):  # keep DRF's auth/throttle headers
        if header in response:
            problem[header] = response[header]
    return problem


def _problem(
    request: Request,
    status: HTTPStatus,
    slug: str,
    *,
    detail: str | None = None,
    errors: list[dict[str, str]] | None = None,
) -> Response:
    body = {
        "type": f"{PROBLEM_BASE_URI}{slug}",
        "title": status.phrase,
        "status": status.value,
        "detail": detail,
        "instance": request.path,
        "request_id": current_context().get("request_id"),
        "errors": errors,
    }
    return Response(
        {k: v for k, v in body.items() if v is not None},
        status=status.value,
        content_type="application/problem+json",
    )


def _flatten(data: Any, prefix: str = "") -> list[dict[str, str]]:
    """Turn DRF's nested error structure into ``[{"field": "lines.0.qty", "message": ...}]``."""
    if isinstance(data, dict):
        return [e for key, value in data.items() for e in _flatten(value, f"{prefix}{key}.")]
    if isinstance(data, list) and all(not isinstance(item, (dict, list)) for item in data):
        field = prefix.rstrip(".") or "non_field_errors"
        return [{"field": field, "message": str(message)} for message in data]
    if isinstance(data, list):
        return [e for index, value in enumerate(data) for e in _flatten(value, f"{prefix}{index}.")]
    return [{"field": prefix.rstrip(".") or "non_field_errors", "message": str(data)}]
```
Register it in settings:
```python
REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "config.exception_handler.problem_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.CursorPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_RATES": {"user": "1000/hour", "anon": "100/hour"},
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
```
Set `DEBUG = False` in production so unexpected errors never render
tracebacks. Unexpected exceptions bypass DRF's handler, so give Django a JSON
500 view as well (otherwise clients get an HTML page):

```python
# config/views.py
def server_error(request: HttpRequest) -> JsonResponse:
    """Problem-details body for unhandled errors; details stay in the logs."""
    return JsonResponse(
        {
            "type": f"{PROBLEM_BASE_URI}internal",
            "title": "Internal Server Error",
            "status": 500,
            "instance": request.path,
            "request_id": current_context().get("request_id"),
        },
        status=500,
        content_type="application/problem+json",
    )


# config/urls.py
handler500 = "config.views.server_error"
```

## Logging and request id

```python
# config/middleware.py
class RequestContextMiddleware:
    """Binds a request id to every log line and emits one access log per request."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = request.headers.get("X-Request-ID") or uuid4().hex
        started = time.perf_counter()
        with log_context(request_id=request_id):
            response = self.get_response(request)
            logger.info(
                "request completed",
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
        response["X-Request-ID"] = request_id
        return response
```
Put it first in `MIDDLEWARE`. In `settings.LOGGING`, reference the kit's
logging module by dotted path:
```python
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "context": {
            "()": "config.logging_config.ContextFilter",
            "static_fields": {"service": "orders"},
        },
        "redact": {"()": "config.logging_config.RedactingFilter"},
    },
    "formatters": {"json": {"()": "config.logging_config.JsonFormatter"}},
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["context", "redact"],
        }
    },
    "root": {"handlers": ["stdout"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        # The middleware already logs every request; keep Django's duplicate 4xx
        # warnings out, but still record 5xx tracebacks (logged with the request id).
        "django.request": {"level": "ERROR"},
    },
}
```

## Production
- Settings split `base/dev/prod`; secrets from env; `SECURE_*` and
  `CSRF_TRUSTED_ORIGINS` set; `ALLOWED_HOSTS` explicit.
- `gunicorn config.wsgi` (or `uvicorn config.asgi` for async views).
- Migrations reviewed like code; no data migrations that import live
  models (use `apps.get_model`).
- `django-cors-headers` with an explicit allow-list; `drf-spectacular` for
  OpenAPI.

## Testing

```python
@pytest.mark.django_db
def test_post_order_returns_201(api_client: APIClient, customer: Customer) -> None:
    api_client.force_authenticate(customer.owner)

    response = api_client.post("/v1/orders", {"customer_id": "c-1", "lines": [...]}, format="json")

    assert response.status_code == 201
```
Use `pytest-django`, factories (`factory_boy`) for models, unit tests for
services and selectors, and API tests for permissions (403/404 for another
user's object), validation and pagination.
