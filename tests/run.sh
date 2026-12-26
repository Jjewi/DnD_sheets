#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${TEST_DATABASE_URL+x}" ]]; then
    export POSTGRES_PASSWORD
    POSTGRES_PASSWORD=$(python -c 'import secrets; print(secrets.token_hex(32))')
    container=$(docker run --rm -d -e POSTGRES_PASSWORD -e POSTGRES_DB=dnd_test \
        -p 127.0.0.1::5432 --tmpfs /var/lib/postgresql/data postgres:15)
    trap 'docker stop "$container" >/dev/null' EXIT
    port=$(docker port "$container" 5432/tcp)
    for attempt in {1..60}; do
        if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d dnd_test -q; then
            break
        fi
        sleep 1
    done
    export TEST_DATABASE_URL="postgresql+asyncpg://postgres:$POSTGRES_PASSWORD@$port/dnd_test"
fi

python -m pytest "$@"
