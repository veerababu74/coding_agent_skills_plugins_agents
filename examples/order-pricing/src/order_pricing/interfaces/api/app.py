"""FastAPI application factory."""

from fastapi import FastAPI

from order_pricing.bootstrap import Container, build_container
from order_pricing.interfaces.api.errors import register_error_handlers
from order_pricing.interfaces.api.middleware import register_middleware
from order_pricing.interfaces.api.routes import health, orders


def create_app(container: Container | None = None) -> FastAPI:
    """Build an isolated app instance; tests pass their own container.

    Logging is configured by the process entry point (``main.serve``), not
    here, so importing or testing the app has no global side effects.
    """
    app = FastAPI(
        title="Order Pricing API",
        version="1.0.0",
        description="Prices and stores orders. Errors use RFC 9457 problem details.",
    )
    app.state.container = container or build_container()
    register_middleware(app)
    register_error_handlers(app)
    app.include_router(orders.router)
    app.include_router(health.router)
    return app
