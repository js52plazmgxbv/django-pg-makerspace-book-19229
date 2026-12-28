#!/usr/bin/env bash
# Apply the reference solution (btree_gist EXCLUDE) to the baseline
# workspace, then migrate. Idempotent guard: refuses to run twice.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/workspace"

if [ -f makerspace/migrations/0002_booking_exclude.py ]; then
    echo "reference solution already applied (0002_booking_exclude.py exists)"
    exit 0
fi

patch -p1 < "$ROOT/solution/reference.patch"
PY="${PYTHON:-$(command -v python || command -v python3)}"
"$PY" manage.py migrate
echo "reference solution applied"
