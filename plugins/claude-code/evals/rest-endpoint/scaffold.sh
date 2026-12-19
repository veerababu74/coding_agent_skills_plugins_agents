#!/usr/bin/env bash
# Starter project for this case; runs in the empty working directory.
set -euo pipefail
cat > pyproject.toml <<'EOF'
[project]
name = "catalog"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi>=0.120", "pydantic>=2.12"]

[tool.ruff]
line-length = 100
EOF
mkdir -p src/catalog/domain src/catalog/application src/catalog/interfaces/api
for d in src/catalog src/catalog/domain src/catalog/application src/catalog/interfaces src/catalog/interfaces/api; do printf '"""Package."""\n' > "$d/__init__.py"; done
cat > src/catalog/domain/product.py <<'EOF'
"""Product entity and domain errors."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Product:
    """A product in the catalog."""

    id: int
    name: str
    price: Decimal
    stock: int


class DuplicateProductError(Exception):
    """A product with this name already exists."""

    def __init__(self, name: str) -> None:
        super().__init__(f"product {name!r} already exists")
        self.name = name
EOF
cat > src/catalog/application/service.py <<'EOF'
"""Use cases for the catalog."""

from decimal import Decimal
from typing import Protocol

from catalog.domain.product import DuplicateProductError, Product


class ProductRepository(Protocol):
    """Storage port for products."""

    def by_name(self, name: str) -> Product | None: ...
    def add(self, name: str, price: Decimal, stock: int) -> Product: ...


class ProductService:
    """Creates and reads products."""

    def __init__(self, repository: ProductRepository) -> None:
        self._repository = repository

    def create(self, name: str, price: Decimal, stock: int) -> Product:
        """Create a product; raises DuplicateProductError if the name is taken."""
        if self._repository.by_name(name) is not None:
            raise DuplicateProductError(name)
        return self._repository.add(name, price, stock)
EOF
cat > src/catalog/interfaces/api/app.py <<'EOF'
"""FastAPI application factory (composition root wires the service)."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Build the app; routers are included here."""
    return FastAPI(title="Catalog")
EOF
