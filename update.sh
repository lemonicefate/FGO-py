#!/bin/sh
set -eu
cd "$(dirname "$0")"
echo "Stop FGO-py first. Syncs dependencies of this downloaded revision only."
exec sh install.sh "$@"
