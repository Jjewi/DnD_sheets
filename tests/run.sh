#!/usr/bin/env bash
# Run from a Python environment with requirements-test.txt installed.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${TEST_DATABASE_URL+x}" ]]; then
    docker compose up -d --wait db
    docker compose exec -T db sh -ec '
        exists=$(psql -U "$POSTGRES_USER" -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = \$\$dnd_test\$\$")
        if [ "$exists" != 1 ]; then
            createdb -U "$POSTGRES_USER" dnd_test
        fi
    '
fi

exec python -m pytest "$@"
