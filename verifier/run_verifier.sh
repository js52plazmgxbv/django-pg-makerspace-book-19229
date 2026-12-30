#!/usr/bin/env bash
# Behavior-only verifier for the makerspace booking task.
# Runs the Django API/rule tests, the lockout tests, and the
# Playwright UI test against the workspace in its current state.
# Exit code is the test runner exit code: 0 means the workspace
# under test satisfies the task, non-zero means it does not.
# The Playwright test skips itself (and says so) when Chromium is
# not installed; that skip is recorded in the output, not hidden.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT:$ROOT/workspace${PYTHONPATH:+:$PYTHONPATH}"
cd "$ROOT/workspace"

START=$(date +%s)
PY="${PYTHON:-${PY:-$(command -v python || command -v python3)}}"
"$PY" -B manage.py test --noinput \
    verifier.test_booking_rules \
    verifier.test_lockout_api \
    verifier.test_e2e_playwright \
    verifier.test_shop_console \
    verifier.test_expanded_rules \
    -v 2
STATUS=$?
END=$(date +%s)
echo "verifier exit=$STATUS elapsed=$((END - START))s"
exit $STATUS
