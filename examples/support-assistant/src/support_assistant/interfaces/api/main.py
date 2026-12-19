"""Process entry point for the HTTP API: ``support-assistant-api``."""

import uvicorn

from support_assistant.bootstrap import build_container, configure_observability
from support_assistant.config import Settings
from support_assistant.interfaces.api.app import create_app

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    """Configure logging and telemetry, build the app and run it."""
    settings = Settings.from_env()
    telemetry = configure_observability(settings)
    try:
        uvicorn.run(create_app(build_container(settings)), host=host, port=port, log_config=None)
    finally:
        if telemetry is not None:
            telemetry.shutdown()


if __name__ == "__main__":
    serve()
