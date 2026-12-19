# Flask

Flask gives you less structure than FastAPI, so impose it: an **app
factory**, **one blueprint per resource**, **explicit schemas**, and
**centralised error handlers**. Business logic stays in the framework-free
`application/` and `domain/` layers.

## Layout

```
src/<pkg>/
├── domain/ application/ infrastructure/  bootstrap.py  logging_config.py
└── interfaces/http/
    ├── app.py          # create_app(container=None) -> Flask
    ├── extensions.py   # container access helper
    ├── schemas.py      # Pydantic (or marshmallow) request/response models
    ├── errors.py       # register_error_handlers(app)
    ├── middleware.py   # request id + access log hooks
    └── blueprints/
        ├── orders.py
        └── health.py
```

## App factory

```python
def create_app(container: Container | None = None) -> Flask:
    """Build an isolated app; tests pass their own container."""
    app = Flask(__name__)
    app.config.from_mapping(JSON_SORT_KEYS=False, MAX_CONTENT_LENGTH=1 * 1024 * 1024)
    app.extensions["container"] = container or build_container()
    register_request_context(app)
    register_error_handlers(app)
    app.register_blueprint(orders_bp, url_prefix="/v1/orders")
    app.register_blueprint(health_bp, url_prefix="/health")
    return app


def get_container() -> Container:
    """Return the container of the current app (use inside requests only)."""
    return cast(Container, current_app.extensions["container"])
```
Configure logging in the WSGI entry point (`wsgi.py`) **before**
`create_app()`, so Flask's `app.logger` propagates to your root config.

## Thin blueprint handlers with Pydantic validation

```python
orders_bp = Blueprint("orders", __name__)


@orders_bp.post("")
def place_order() -> tuple[dict[str, object], int, dict[str, str]]:
    """Create an order from the JSON body."""
    payload = OrderCreate.model_validate(request.get_json(silent=False))  # ValidationError -> 422
    order = get_container().place_order.execute(payload.to_command())
    location = url_for("orders.get_order", order_id=order.id)
    return (
        OrderOut.from_domain(order).model_dump(mode="json"),
        HTTPStatus.CREATED,
        {"Location": location},
    )


@orders_bp.get("/<order_id>")
def get_order(order_id: str) -> dict[str, object]:
    """Return one order by id."""
    order = get_container().order_queries.get(OrderId(order_id))
    return OrderOut.from_domain(order).model_dump(mode="json")
```
- Pydantic schemas work unchanged in Flask (same `schemas.py` style as the
  FastAPI guide). `marshmallow` + `flask-smorest` is the alternative if you
  want generated OpenAPI docs.
- Parse query params through a schema too:
  `PageParams.model_validate(request.args.to_dict())`.

## Centralised errors (problem+json)

```python
PROBLEM = "application/problem+json"


def _problem(
    status: HTTPStatus,
    slug: str,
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
    response = jsonify({k: v for k, v in body.items() if v is not None})
    response.status_code, response.mimetype = status.value, PROBLEM
    return response


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ValidationError)  # pydantic
    def _validation(exc: ValidationError) -> Response:
        errors = [
            {"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()
        ]
        return _problem(
            HTTPStatus.UNPROCESSABLE_ENTITY, "validation-error", "Invalid fields.", errors
        )

    @app.errorhandler(AppError)
    def _app_error(exc: AppError) -> Response:
        for error_type, status, slug in DOMAIN_ERROR_STATUS:
            if isinstance(exc, error_type):
                return _problem(status, slug, str(exc))
        app.logger.error("application error", exc_info=exc)
        return _problem(HTTPStatus.INTERNAL_SERVER_ERROR, "internal")

    @app.errorhandler(HTTPException)  # werkzeug 404/405/413/...
    def _http_error(exc: HTTPException) -> Response:
        status = HTTPStatus(exc.code or 500)
        return _problem(status, status.phrase.lower().replace(" ", "-"), exc.description)

    @app.errorhandler(Exception)  # last resort
    def _unexpected(exc: Exception) -> Response:
        logging.getLogger(__name__).exception("unhandled error")
        return _problem(HTTPStatus.INTERNAL_SERVER_ERROR, "internal")
```
Make sure `request.get_json()` errors (bad JSON) surface as 400 via the
`HTTPException` handler.

## Request id + access log

```python
def register_request_context(app: Flask) -> None:
    @app.before_request
    def _enter() -> None:
        g.request_id = request.headers.get("X-Request-ID") or uuid4().hex
        g.started = time.perf_counter()
        g.log_ctx = log_context(request_id=g.request_id)
        g.log_ctx.__enter__()

    @app.after_request
    def _access_log(response: Response) -> Response:
        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - g.started) * 1000, 1),
            },
        )
        response.headers["X-Request-ID"] = g.request_id
        return response

    @app.teardown_request
    def _exit(_exc: BaseException | None) -> None:
        if (ctx := g.pop("log_ctx", None)) is not None:
            ctx.__exit__(None, None, None)
```

## Production
- Serve with `gunicorn "pkg.interfaces.http.wsgi:app"`; never `app.run()`
  in production, never `debug=True`.
- `flask-cors` with explicit origins; `flask-limiter` for rate limits.
- SQLAlchemy: a session per request (`scoped_session` or Flask-SQLAlchemy),
  passed into repositories via the container. Commit/rollback in the
  unit of work, not in views.

## Testing

```python
@pytest.fixture
def client(container: Container) -> FlaskClient:
    app = create_app(container)
    app.config.update(TESTING=True)
    return app.test_client()


def test_post_order_returns_201(client: FlaskClient) -> None:
    response = client.post("/v1/orders", json={...})

    assert response.status_code == 201
    assert response.headers["Location"].startswith("/v1/orders/")
```
