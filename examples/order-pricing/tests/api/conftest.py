from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from order_pricing.bootstrap import Container, build_container
from order_pricing.config import Environment, Settings
from order_pricing.interfaces.api.app import create_app


@pytest.fixture
def container() -> Container:
    return build_container(Settings(environment=Environment.TEST))


@pytest.fixture
def client(container: Container) -> Iterator[TestClient]:
    with TestClient(create_app(container), raise_server_exceptions=False) as test_client:
        yield test_client
