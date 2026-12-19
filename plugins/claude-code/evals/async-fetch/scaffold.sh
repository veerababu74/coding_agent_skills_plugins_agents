#!/usr/bin/env bash
# Starter project for this case; runs in the empty working directory.
set -euo pipefail
cat > pyproject.toml <<'EOF'
[project]
name = "fetcher"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi>=0.120", "httpx>=0.28"]

[tool.ruff]
line-length = 100
EOF
mkdir -p src/fetcher
printf '"""Service that downloads pages for indexing."""\n' > src/fetcher/__init__.py
