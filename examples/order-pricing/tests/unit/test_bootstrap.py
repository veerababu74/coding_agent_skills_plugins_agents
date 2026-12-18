from pathlib import Path

import pytest

from order_pricing.bootstrap import build_container
from order_pricing.config import Environment, Settings
from order_pricing.infrastructure.repositories import (
    InMemoryOrderRepository,
    JsonFileOrderRepository,
)


def test_build_container_uses_in_memory_storage_by_default() -> None:
    container = build_container(Settings(environment=Environment.TEST))

    assert isinstance(container.orders, InMemoryOrderRepository)


def test_build_container_uses_json_storage_when_file_configured(tmp_path: Path) -> None:
    container = build_container(Settings(orders_file=tmp_path / "orders.json"))

    assert isinstance(container.orders, JsonFileOrderRepository)


def test_settings_from_env_reads_prefixed_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_LOG_LEVEL", "warning")
    monkeypatch.setenv("APP_ORDERS_FILE", "/data/orders.json")
    monkeypatch.setenv("APP_SERVICE_NAME", "orders")

    settings = Settings.from_env()

    assert settings.environment is Environment.PRODUCTION
    assert settings.log_level == "WARNING"
    assert settings.orders_file == Path("/data/orders.json")
    assert settings.log_json is True
    assert settings.service_name == "orders"


def test_system_clock_returns_timezone_aware_time() -> None:
    assert build_container(Settings()).clock.now().tzinfo is not None
