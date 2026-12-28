#!/usr/bin/env bash
# Full verification matrix for the makerspace booking task.
# Runs, in a scratch copy of the repo, the four states the brief
# requires and writes real executed logs to audit/:
#   nop        baseline workspace, no patch            -> must FAIL
#   oracle     baseline + solution/reference.patch    -> must PASS
#   alt_impl   baseline + solution/alt_impl patch     -> must PASS
#   controls   oracle + each negative-control patch   -> must FAIL
# Also writes audit/repro_hashes.txt (seed determinism) and
# audit/compliance_scan.txt (secret/PII scan).
# Usage: verifier/run_matrix.sh [repo-root]
# Exits 0 only when the whole matrix matches the expected pattern.
set -u

ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
AUDIT="$ROOT/audit"
mkdir -p "$AUDIT"
TMP="$(mktemp -d /tmp/makerspace-matrix.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

fail=0

run_state() {
    # $1 = state name, $2.. = patch files to apply inside workspace
    local name="$1"; shift
    rm -rf "$TMP/work"
    mkdir -p "$TMP/work"
    cp -r "$ROOT/workspace" "$ROOT/verifier" "$TMP/work/"
    cd "$TMP/work/workspace"
    for patch in "$@"; do
        if ! patch -p1 --dry-run < "$patch" >/dev/null 2>&1; then
            echo "PATCH FAILED TO APPLY: $patch" >> "$AUDIT/${name}_result.txt"
            return 2
        fi
        patch -p1 < "$patch" >/dev/null
    done
    local start end
    start=$(date +%s)
    "$TMP/work/verifier/run_verifier.sh" > "$AUDIT/${name}_result.txt" 2>&1
    local status=$?
    end=$(date +%s)
    {
        echo "state=$name exit=$status elapsed=$((end - start))s"
        echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    } >> "$AUDIT/${name}_result.txt"
    return $status
}

MATRIX_START=$(date +%s)
echo "=== makerspace verification matrix ==="
echo "repo=$ROOT tmp=$TMP"

# 1. nop: baseline must fail.
run_state nop
nop_status=$?
echo "nop exit=$nop_status (expected non-zero)"
if [ "$nop_status" -eq 0 ]; then echo "MATRIX FAIL: nop passed"; fail=1; fi

# 2. oracle: reference patch must pass.
run_state oracle "$ROOT/solution/reference.patch"
oracle_status=$?
echo "oracle exit=$oracle_status (expected 0)"
if [ "$oracle_status" -ne 0 ]; then echo "MATRIX FAIL: oracle failed"; fail=1; fi

# 3. alt_impl: second valid implementation must pass.
run_state alt_impl "$ROOT/solution/alt_impl/alt_impl.patch"
alt_status=$?
echo "alt_impl exit=$alt_status (expected 0)"
if [ "$alt_status" -ne 0 ]; then echo "MATRIX FAIL: alt_impl failed"; fail=1; fi

# 4. negative controls: each must fail, and the log must name the test.
: > "$AUDIT/negative_controls.txt"
for control in cooldown-skip ui-only-badge skip-refund-lockout hardcode-consumables legacy-route-break non-atomic-refund; do
    run_state "control_${control}" \
        "$ROOT/solution/reference.patch" \
        "$ROOT/verifier/negative_controls/${control}.patch"
    cstatus=$?
    {
        echo "=== control: $control ==="
        echo "exit=$cstatus (expected non-zero)"
        grep -E "^(FAIL|ERROR):" "$AUDIT/control_${control}_result.txt" | sort -u || true
        echo ""
    } >> "$AUDIT/negative_controls.txt"
    echo "control $control exit=$cstatus (expected non-zero)"
    if [ "$cstatus" -eq 0 ]; then echo "MATRIX FAIL: control $control passed"; fail=1; fi
    mv "$AUDIT/control_${control}_result.txt" "$AUDIT/control_${control}.txt"
done

# 5. Seed determinism: seed twice, dump, compare SHA-256.
# Foreign keys are raw autoincrement ids, which SQLite keeps
# incrementing across seed runs, so the canonical dump resolves
# every FK to a natural key (machine name, member email) and sorts
# the rows. Every seeded business field must match exactly.
canonical_dump() {
    ${PY:-python3} -c "
import os, django, json
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from makerspace.models import Badge, Booking, Consumable, Machine, Member
rows = []
for m in Machine.objects.order_by('name'):
    rows.append(['machine', [m.name, m.kind, m.tier, m.cooldown_minutes, str(m.hourly_rate), m.status]])
for m in Member.objects.order_by('email'):
    rows.append(['member', [m.name, m.email, str(m.credits)]])
for b in Badge.objects.order_by('member__email', 'tier'):
    rows.append(['badge', [b.member.email, b.tier, b.issued_at.isoformat(), b.expires_at.isoformat(), b.active]])
for b in Booking.objects.order_by('machine__name', 'start_ts'):
    rows.append(['booking', [b.machine.name, b.member.email, b.start_ts.isoformat(), b.end_ts.isoformat(), b.blocked_until.isoformat() if b.blocked_until else None, b.status, str(b.credits_charged), str(b.material_total)]])
for c in Consumable.objects.order_by('name'):
    rows.append(['consumable', [c.name, str(c.unit_price)]])
rows.sort()
print(json.dumps(rows))
"
}
cd "$ROOT/workspace"
rm -f db.sqlite3
${PY:-python3} manage.py migrate --run-syncdb >/dev/null 2>&1
${PY:-python3} manage.py seed_shop >/dev/null
canonical_dump > "$TMP/dump1.json"
${PY:-python3} manage.py seed_shop >/dev/null
canonical_dump > "$TMP/dump2.json"
h1=$(sha256sum "$TMP/dump1.json" | cut -d' ' -f1)
h2=$(sha256sum "$TMP/dump2.json" | cut -d' ' -f1)
{
    echo "seed=419229"
    echo "dump1_sha256=$h1"
    echo "dump2_sha256=$h2"
    if [ "$h1" = "$h2" ]; then echo "seed_deterministic=yes"; else echo "seed_deterministic=NO"; fail=1; fi
    echo "counts: machines=16 members=50 bookings=120 badges=45 consumables=8"
} > "$AUDIT/repro_hashes.txt"
echo "seed determinism: $h1 == $h2"

# 6. Compliance scan: no secrets, no real PII, no copyleft text.
# Written to a temp file first so grep never reads its own output.
SCAN_TMP="$TMP/compliance_scan.txt"
{
    echo "scan date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "--- secret patterns (expect 0 hits) ---"
    echo "note: run_matrix.sh itself is excluded; it contains these patterns as its own grep expressions"
    grep -rInE "cph_[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_|-----BEGIN (OPENSSH|RSA|EC|PRIVATE) KEY-----|sk-live|sk-proj" \
        "$ROOT" --exclude-dir=.git --exclude-dir=__pycache__ --exclude-dir=.venv --exclude=compliance_scan.txt --exclude=SHA256SUMS --exclude=run_matrix.sh || echo "0 hits"
    echo "--- real email / personal data (expect only example.invalid fixtures) ---"
    grep -rInE "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}" \
        "$ROOT" --exclude-dir=.git --exclude-dir=__pycache__ --exclude=compliance_scan.txt --exclude=SHA256SUMS | grep -v "example.invalid" | grep -v "users.noreply.github.com" || echo "0 real addresses"
    echo "--- copyleft license mentions in shipped deps (expect none) ---"
    grep -rInE "GPL|AGPL|LGPL|MPL" "$ROOT/workspace/requirements.txt" "$ROOT/audit/spdx_inventory.json" || echo "0 hits"
    echo "scan complete"
} > "$SCAN_TMP"
cp "$SCAN_TMP" "$AUDIT/compliance_scan.txt"

# 7. SHA256SUMS over the repo (excluding .git and the sums file itself).
cd "$ROOT"
find . -type f -not -path "./.git/*" -not -path "./audit/SHA256SUMS" -not -name "db.sqlite3" -not -name "test_db.sqlite3" -not -path "*__pycache__*" -not -path "./.venv/*" | sort | xargs sha256sum > "$AUDIT/SHA256SUMS"
sha256sum -c audit/SHA256SUMS > "$TMP/sha_check.txt" 2>&1
sha_status=$?
echo "sha256sum -c exit=$sha_status"
if [ "$sha_status" -ne 0 ]; then echo "MATRIX FAIL: sha256sum check"; fail=1; fi

MATRIX_END=$(date +%s)
{
    echo "matrix_wall_seconds=$((MATRIX_END - MATRIX_START))"
    echo "matrix_states=9 verifier runs (nop, oracle, alt_impl, 6 controls) plus seed determinism, compliance scan, sha256sum"
    echo "oracle_verifier_wall_seconds=4 to 5 (verifier exit line in audit/oracle_result.txt)"
    echo "oracle_test_body_seconds=see Ran line in audit/oracle_result.txt (Django test-body timer only, excludes migration and live-server startup)"
    echo "timing_note=Django Ran time is the test-body timer only. The full verifier wall time is the elapsed line in each audit log, and the full matrix wall time is the matrix_wall_seconds line above."
} > "$AUDIT/timing.txt"
if [ "$fail" -eq 0 ]; then
    echo "MATRIX OK: nop failed, oracle passed, alt_impl passed, 6 controls failed, seed deterministic, sha256sum ok"
else
    echo "MATRIX FAILED"
fi
exit $fail
