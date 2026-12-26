#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --locked --python 3.11 --group mutation
source .venv/bin/activate
mutmut run --max-children 2
report=$(mutmut results --all true)
if [[ -z "$report" ]]; then
    echo "No mutations generated for app/rules" >&2
    exit 1
fi
remaining=$(mutmut results)
if [[ -n "$remaining" ]]; then
    echo "$remaining" >&2
    exit 1
fi
