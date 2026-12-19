# FastAPI

A complete, tested implementation of everything here lives in
`examples/order-pricing/src/order_pricing/interfaces/api/` in the kit repo.

## Layout

```
src/<pkg>/
├── domain/ application/ infrastructure/   # framework-free core (unchanged by the API)
├── bootstrap.py                            # build_container(settings) -> Container
├── logging_config.py                       # from the python-logging skill
└── interfaces/api/
    ├── app.py            # create_app(container=None) -> FastAPI
    ├── main.py           # serve(): configure logging, uvicorn.run(..., log_config=None)
    ├── dependencies.py   # Depends providers: container -> use cases
    ├── schemas.py        # Pydantic request/response models + Problem
    ├── errors.py         # domain errors -> problem+json, in ONE place
    ├── middleware.py     # request id, access log, last-resort 500
    └── routes/
        ├── orders.py     # one APIRouter per resource
        └── health.py
```

## App factory (no import-time side effects)

```python
def create_app(container: Container | None = None) -> FastAPI:
    app = FastAPI(title="Order Pricing API", version="1.0.0", description="...")
    app.state.container = container or build_container()
    register_middleware(app)
    register_error_handlers(app)
    app.include_router(orders.router)
    app.include_router(health.router)
    return app
```
Logging is configured by the entry point (`serve()`), never by `create_app`,
so tests and imports stay side-effect free. For startup/shutdown resources
(DB pools, HTTP clients) use a `lifespan` async context manager and close them
on exit.

## Dependency injection with `Annotated`

```python
def get_container(request: Request) -> Container:
    return cast(Container, request.app.state.container)


ContainerDep = Annotated[Container, Depends(get_container)]


def get_place_order(container: ContainerDep) -> PlaceOrder:
    return container.place_order


PlaceOrderDep = Annotated[PlaceOrder, Depends(get_place_order)]
```
- Always the `Annotated[..., Depends()]` form (ruff `FAST002`), not
  `= Depends()` defaults.
- Tests: pass a container built with fakes to `create_app`, or use
  `app.dependency_overrides[get_place_order] = lambda: fake`.
- Auth: `CurrentUser = Annotated[User, Depends(get_current_user)]`, where
  `get_current_user` validates the bearer token and raises
  `HTTPException(401, headers={"WWW-Authenticate": "Bearer"})`.

## Thin handlers

```python
router = APIRouter(prefix="/v1/orders", tags=["orders"])


@router.post("", status_code=HTTPStatus.CREATED, summary="Place an order", responses=_INVALID)
def place_order(
    payload: OrderCreate, request: Request, response: Response, use_case: PlaceOrderDep
) -> OrderOut:
    """Create an order from the request body."""
    order = use_case.execute(payload.to_command())
    response.headers["Location"] = str(request.url_for("get_order", order_id=order.id))
    return OrderOut.from_domain(order)
```
- The return annotation is the response model (FastAPI validates and filters
  the output).
- `def` (sync) handlers run in a threadpool: use them when the use case is
  sync. Use `async def` **only** if everything awaited is async (asyncpg,
  httpx.AsyncClient). Never call blocking I/O inside `async def`.
- Query params with bounds:
  `limit: Annotated[int, Query(ge=1, le=100)] = 20`.

## Schemas (Pydantic v2)

```python
class _InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OrderLineIn(_InputModel):
    sku: str = Field(min_length=1, max_length=64, examples=["BOOK-123"])
    unit_price: Money = Field(ge=0, examples=["12.50"])
    quantity: int = Field(gt=0, le=10_000)


class OrderCreate(_InputModel):
    customer_id: str = Field(min_length=1, max_length=64)
    lines: list[OrderLineIn] = Field(min_length=1, max_length=100)

    def to_command(self) -> PlaceOrderCommand: ...  # HTTP -> application


class OrderOut(BaseModel):
    @classmethod
    def from_domain(cls, order: Order) -> Self: ...  # domain -> HTTP
```
Input and output models are separate; mapping methods live on the schemas
(the adapter), never on domain models. `Decimal` serialises as a string in
JSON mode, which is right for money.

## Errors: one mapping table

```python
DOMAIN_ERROR_STATUS = (
    (OrderNotFoundError, HTTPStatus.NOT_FOUND, "order-not-found"),
    (DomainError, HTTPStatus.UNPROCESSABLE_ENTITY, "business-rule-violation"),
)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError) -> JSONResponse: ...
    @app.exception_handler(RequestValidationError)
    def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse: ...
    @app.exception_handler(StarletteHTTPException)  # 404/405 from routing too
    def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse: ...
```
All return `application/problem+json` with `request_id`. Unknown exceptions
are caught in the middleware (inside the log context, so the traceback is
tagged with the request id) and become a generic 500.

## Middleware: request id + access log

```python
async def request_context_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    request_id = _request_id_from(request)  # reuse sane incoming header or uuid4
    started = time.perf_counter()
    with log_context(request_id=request_id):
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled error")
            response = problem_response(
                request, status=HTTPStatus.INTERNAL_SERVER_ERROR, slug="internal"
            )
        logger.info(
            "request completed",
            extra={"method": ..., "path": ..., "status": ..., "duration_ms": ...},
        )
    response.headers["X-Request-ID"] = request_id
    return response
```
For very high throughput, rewrite as pure ASGI middleware (avoids
`BaseHTTPMiddleware` overhead).

## Production settings
- Serve with `uvicorn` (or `gunicorn -k uvicorn.workers.UvicornWorker`)
  behind a proxy; `--proxy-headers`, and `--forwarded-allow-ips` set to the
  proxy.
- `CORSMiddleware` with an explicit `allow_origins` list.
- Disable docs in production if the API is private:
  `FastAPI(docs_url=None, redoc_url=None)` driven by settings.
- Database: SQLAlchemy 2.0 session per request via a dependency with
  `yield`; repositories receive the session.

## Testing

```python
@pytest.fixture
def client(container: Container) -> Iterator[TestClient]:
    with TestClient(create_app(container), raise_server_exceptions=False) as test_client:
        yield test_client


def test_get_missing_order_returns_404_problem(client: TestClient) -> None:
    response = client.get("/v1/orders/nope", headers={"X-Request-ID": "req-1"})

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["request_id"] == "req-1"
```
Cover per endpoint: success, validation 422 (parametrised), not-found,
auth 401/403, conflict, pagination bounds, and the OpenAPI document.
