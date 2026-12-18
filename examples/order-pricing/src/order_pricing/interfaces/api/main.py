"""Process entry point for the HTTP API: ``order-pricing-api``."""

import uvicorn

from order_pricing.bootstrap import build_container, configure_logging
from order_pricing.interfaces.api.app import create_app

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    """Configure logging, build the app and run it with uvicorn."""
    container = build_container()
    configure_logging(container.settings)
    # log_config=None keeps uvicorn from overriding our logging setup.
    uvicorn.run(create_app(container), host=host, port=port, log_config=None)


if __name__ == "__main__":
    serve()
