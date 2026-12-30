#!/bin/sh
# Milestone checkpoint for m1-badge-gate. Runs the milestone behavior
# tests plus the compliance scan, writing every output to a
# temporary directory so the checkout stays byte identical.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
export PYTHONPATH="$ROOT:$ROOT/workspace${PYTHONPATH:+:$PYTHONPATH}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
cd "$ROOT/workspace"
python3 -B manage.py test --noinput verifier.test_booking_rules.BookingRulesTest.test_missing_badge_returns_403 verifier.test_booking_rules.BookingRulesTest.test_expired_badge_returns_403 verifier.test_booking_rules.BookingRulesTest.test_valid_badge_books_201 verifier.test_expanded_rules.ExpandedRulesTest.test_inactive_badge_is_rejected verifier.test_expanded_rules.ExpandedRulesTest.test_future_badge_is_rejected -v 1 > "$TMP/tests.txt" 2>&1
STATUS=$?
tail -n 20 "$TMP/tests.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m1-badge-gate: FAIL (tests exit $STATUS)"
    exit 1
fi
python3 -B "$ROOT/verifier/compliance_scan.py" --root "$ROOT" --out-dir "$TMP" > "$TMP/scan.txt" 2>&1
STATUS=$?
cat "$TMP/scan.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m1-badge-gate: FAIL (compliance scan exit $STATUS)"
    exit 1
fi
echo "checkpoint m1-badge-gate: PASS"
exit 0
