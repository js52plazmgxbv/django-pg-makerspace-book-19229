#!/bin/sh
# Milestone checkpoint for m3-lockout-refunds. Runs the milestone behavior
# tests plus the compliance scan, writing every output to a
# temporary directory so the checkout stays byte identical.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
export PYTHONPATH="$ROOT:$ROOT/workspace${PYTHONPATH:+:$PYTHONPATH}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
cd "$ROOT/workspace"
python3 -B manage.py test --noinput verifier.test_lockout_api verifier.test_expanded_rules.ExpandedRulesTest.test_lockout_partial_overlap_and_survivors verifier.test_expanded_rules.ExpandedRulesTest.test_lockout_refund_uses_recorded_charge_per_booking -v 1 > "$TMP/tests.txt" 2>&1
STATUS=$?
tail -n 20 "$TMP/tests.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m3-lockout-refunds: FAIL (tests exit $STATUS)"
    exit 1
fi
python3 -B "$ROOT/verifier/compliance_scan.py" --root "$ROOT" --out-dir "$TMP" > "$TMP/scan.txt" 2>&1
STATUS=$?
cat "$TMP/scan.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m3-lockout-refunds: FAIL (compliance scan exit $STATUS)"
    exit 1
fi
echo "checkpoint m3-lockout-refunds: PASS"
exit 0
