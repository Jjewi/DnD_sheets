#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --locked --python 3.11
source .venv/bin/activate
ruff check .
ruff format --check app tests alembic/env.py
./tests/run.sh "$@"
pip-audit --local
