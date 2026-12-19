"""Typed application settings loaded once from the environment."""

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Self

ENV_PREFIX = "APP_"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})


class Environment(StrEnum):
    """Deployment environments."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable configuration.

    Attributes:
        environment: Where the process runs; drives safe defaults.
        log_level: Minimum log level for application loggers.
        log_json: JSON log lines (production) instead of readable console output.
        service_name: Added to every log line to tell services apart.
        orders_file: JSON storage file; ``None`` keeps orders in memory.
        database_url: SQLAlchemy URL (e.g. ``postgresql+psycopg://...``); wins over
            ``orders_file``. Run ``alembic upgrade head`` before starting.
    """

    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    log_json: bool = False
    service_name: str = "order-pricing"
    orders_file: Path | None = None
    database_url: str | None = None

    @classmethod
    def from_env(cls) -> Self:
        """Build settings from ``APP_*`` environment variables."""
        environment = Environment(os.getenv(f"{ENV_PREFIX}ENV", Environment.DEVELOPMENT))
        orders_file = os.getenv(f"{ENV_PREFIX}ORDERS_FILE")
        # JSON logs default to on in production, off elsewhere, unless set explicitly.
        default_json = "true" if environment is Environment.PRODUCTION else "false"
        return cls(
            environment=environment,
            log_level=os.getenv(f"{ENV_PREFIX}LOG_LEVEL", "INFO").upper(),
            log_json=os.getenv(f"{ENV_PREFIX}LOG_JSON", default_json).lower() in TRUE_VALUES,
            service_name=os.getenv(f"{ENV_PREFIX}SERVICE_NAME", "order-pricing"),
            orders_file=Path(orders_file) if orders_file else None,
            database_url=os.getenv(f"{ENV_PREFIX}DATABASE_URL") or None,
        )
