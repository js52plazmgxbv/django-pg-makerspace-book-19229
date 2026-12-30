#!/bin/sh
# Milestone checkpoint for m4-materials-and-catalog. Runs the milestone behavior
# tests plus the compliance scan, writing every output to a
# temporary directory so the checkout stays byte identical.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
export PYTHONPATH="$ROOT:$ROOT/workspace${PYTHONPATH:+:$PYTHONPATH}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
cd "$ROOT/workspace"
python3 -B manage.py test --noinput verifier.test_booking_rules.BookingRulesTest.test_consumables_sync_totals_in_api verifier.test_booking_rules.BookingRulesTest.test_consumables_different_quantities_sync verifier.test_booking_rules.BookingRulesTest.test_legacy_catalog_api_unchanged verifier.test_booking_rules.BookingRulesTest.test_legacy_catalog_page_unchanged verifier.test_expanded_rules.ExpandedRulesTest.test_consumable_lines_accumulate_across_requests verifier.test_shop_console -v 1 > "$TMP/tests.txt" 2>&1
STATUS=$?
tail -n 20 "$TMP/tests.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m4-materials-and-catalog: FAIL (tests exit $STATUS)"
    exit 1
fi
python3 -B "$ROOT/verifier/compliance_scan.py" --root "$ROOT" --out-dir "$TMP" > "$TMP/scan.txt" 2>&1
STATUS=$?
cat "$TMP/scan.txt"
if [ "$STATUS" -ne 0 ]; then
    echo "checkpoint m4-materials-and-catalog: FAIL (compliance scan exit $STATUS)"
    exit 1
fi
echo "checkpoint m4-materials-and-catalog: PASS"
exit 0
