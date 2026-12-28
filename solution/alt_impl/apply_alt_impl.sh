#!/usr/bin/env bash
# Apply the alternate implementation (trigger + SELECT FOR UPDATE,
# no btree_gist) to the baseline workspace, then migrate.
# Idempotent guard: refuses to run twice.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/workspace"

if [ -f makerspace/migrations/0002_booking_trigger.py ]; then
    echo "alt implementation already applied (0002_booking_trigger.py exists)"
    exit 0
fi

patch -p1 < "$ROOT/solution/alt_impl/alt_impl.patch"
PY="${PYTHON:-$(command -v python || command -v python3)}"
"$PY" manage.py migrate
echo "alt implementation applied"
