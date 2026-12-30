#!/bin/sh
# Milestone checkpoint for m2-cooldown-slots. Runs the milestone behavior
# tests plus the compliance scan, writing every output to a
# temporary directory so the checkout stays byte identical.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
export PYTHONPATH="$ROOT:$ROOT/workspace${PYTHONPATH:+:$PYTHONPATH}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
cd "$ROOT/workspace"
python3 -B manage.py test --noinput verifier.test_booking_rules.BookingRulesTest.test_cooldown_window_rejected_409 verifier.test_booking_rules.BookingRulesTest.test_after_cooldown_books_201 verifier.test_booking_rules.BookingRulesTest.test_sixteen_parallel_posts_yield_one_201_fifteen_409 verifier.test_expanded_rules.ExpandedRulesTest.test_tier1_turnaround_boundary verifier.test_expanded_rules.ExpandedRulesTest.test_booking_ending_into_next_blocked_interval -v 1 > "$TMP/tests.txt" 2>&1
STATUS=$?
tail -n 20 "$TMP/tests.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m2-cooldown-slots: FAIL (tests exit $STATUS)"
    exit 1
fi
python3 -B "$ROOT/verifier/compliance_scan.py" --root "$ROOT" --out-dir "$TMP" > "$TMP/scan.txt" 2>&1
STATUS=$?
cat "$TMP/scan.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m2-cooldown-slots: FAIL (compliance scan exit $STATUS)"
    exit 1
fi
echo "checkpoint m2-cooldown-slots: PASS"
exit 0
