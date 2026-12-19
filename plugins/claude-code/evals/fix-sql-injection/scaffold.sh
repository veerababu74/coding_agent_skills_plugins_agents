#!/usr/bin/env bash
# Starter project for this case; runs in the empty working directory.
set -euo pipefail
cat > pyproject.toml <<'EOF'
[project]
name = "users"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = []

[tool.ruff]
line-length = 100
EOF
mkdir -p src/users
printf '"""User accounts."""\n' > src/users/__init__.py
cat > src/users/repo.py <<'EOF'
import sqlite3

def find_user(name):
    conn = sqlite3.connect('app.db')
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE name = '" + name + "'")
    return cur.fetchall()
EOF
