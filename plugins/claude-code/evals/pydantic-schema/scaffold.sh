#!/usr/bin/env bash
# Starter project for this case; runs in the empty working directory.
set -euo pipefail
cat > pyproject.toml <<'EOF'
[project]
name = "crm"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi>=0.120", "pydantic>=2.12", "pydantic-settings>=2.11", "email-validator>=2.3"]

[tool.ruff]
line-length = 100
EOF
mkdir -p src/crm/api
printf '"""Customer relationship service."""\n' > src/crm/__init__.py
printf '"""HTTP API."""\n' > src/crm/api/__init__.py
