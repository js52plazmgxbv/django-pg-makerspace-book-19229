#!/usr/bin/env bash
# Apply a solution implementation to the starting workspace, then
# migrate. ALT=1 selects the alternate implementation instead.
# Patch paths are relative to the repository root, so the applier
# target is the root and it writes into workspace/ below it.
# Running the script again after a successful apply is a no-op.
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-$(command -v python || command -v python3)}"
cd "$ROOT/workspace"

if [ "${ALT:-0}" = "1" ]; then
    if [ -f makerspace/migrations/0002_booking_trigger.py ]; then
        echo "alt implementation already applied"
        exit 0
    fi
    "$PY" -B "$ROOT/solution/apply_patch.py" "$ROOT" \
        "$ROOT/solution/alt_impl.patch"
    "$PY" -B manage.py migrate
    echo "alt implementation applied"
    exit 0
fi

if [ -f makerspace/migrations/0002_booking_exclude.py ]; then
    echo "reference solution already applied"
    exit 0
fi

"$PY" -B "$ROOT/solution/apply_patch.py" "$ROOT" \
    "$ROOT/solution/reference.patch"
"$PY" -B manage.py migrate
echo "reference solution applied"
