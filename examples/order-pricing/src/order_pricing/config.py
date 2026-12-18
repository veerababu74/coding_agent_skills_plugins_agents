"""Typed application settings loaded once from the environment."""

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Self

ENV_PREFIX = "APP_"


class Environment(StrEnum):
    """Deployment environments."""

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable configuration. ``orders_file=None`` keeps orders in memory."""

    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    orders_file: Path | None = None

    @classmethod
    def from_env(cls) -> Self:
        """Build settings from ``APP_*`` environment variables."""
        orders_file = os.getenv(f"{ENV_PREFIX}ORDERS_FILE")
        return cls(
            environment=Environment(os.getenv(f"{ENV_PREFIX}ENV", Environment.DEVELOPMENT)),
            log_level=os.getenv(f"{ENV_PREFIX}LOG_LEVEL", "INFO").upper(),
            orders_file=Path(orders_file) if orders_file else None,
        )
