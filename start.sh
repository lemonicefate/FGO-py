#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run sh install.sh first." >&2; exit 1; }
exec .venv/bin/python FGO-py/fgoHeadless.py "$@"
