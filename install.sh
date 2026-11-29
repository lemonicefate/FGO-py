#!/bin/sh
set -eu
cd "$(dirname "$0")"
command -v uv >/dev/null 2>&1 || { echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/" >&2; exit 1; }
exec uv run --isolated --no-project --python 3.11 python scripts/sync_env.py "$@"
