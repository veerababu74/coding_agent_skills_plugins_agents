#!/usr/bin/env bash
# Starter project for this case; runs in the empty working directory.
set -euo pipefail
cat > pyproject.toml <<'EOF'
[project]
name = "shop"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["sqlalchemy>=2.0", "alembic>=1.16", "psycopg[binary]>=3.2"]

[tool.ruff]
line-length = 100
EOF
mkdir -p src/shop
cat > src/shop/__init__.py <<'EOF'
"""Online shop backend."""
EOF
mkdir -p migrations/versions
cat > alembic.ini <<'EOF'
[alembic]
script_location = migrations
EOF
cat > migrations/env.py <<'EOF'
"""Alembic environment: autogenerate compares against shop.models (Base.metadata)."""
EOF
