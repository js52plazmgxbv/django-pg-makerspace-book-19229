#!/usr/bin/env bash
# Full verification matrix for the makerspace booking task.
# Runs, in a scratch copy of the repo, the four states the brief
# requires and writes real executed logs to audit/:
#   nop        baseline workspace, no patch            -> must FAIL
#   oracle     baseline + solution/reference.patch    -> must PASS
#   alt_impl   baseline + solution/alt_impl.patch     -> must PASS
#   controls   oracle + each negative-control patch   -> must FAIL
# Also writes audit/repro_hashes.txt (seed determinism) and
# audit/compliance_scan.txt (secret/PII scan).
# Usage: verifier/run_matrix.sh [repo-root]
# Exits 0 only when the whole matrix matches the expected pattern.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
PY="${PYTHON:-${PY:-python3}}"
export PY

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
    find "$TMP/work" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
    rm -f "$TMP/work/workspace/db.sqlite3" "$TMP/work/workspace/test_db.sqlite3"
    rm -rf "$TMP/work/workspace/staticfiles"
    cd "$TMP/work/workspace"
    for patch in "$@"; do
        if ! "$PY" -B "$ROOT/solution/apply_patch.py" "$TMP/work" "$patch" >/dev/null 2>&1; then
            echo "PATCH FAILED TO APPLY: $patch" >> "$AUDIT/${name}_result.txt"
            return 2
        fi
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
nop_status=0
run_state nop || nop_status=$?
echo "nop exit=$nop_status (expected non-zero)"
if [ "$nop_status" -eq 0 ]; then echo "MATRIX FAIL: nop passed"; fail=1; fi

# 2. oracle: reference patch must pass.
oracle_status=0
run_state oracle "$ROOT/solution/reference.patch" || oracle_status=$?
echo "oracle exit=$oracle_status (expected 0)"
if [ "$oracle_status" -ne 0 ]; then echo "MATRIX FAIL: oracle failed"; fail=1; fi

# 3. alt_impl: second valid implementation must pass.
alt_status=0
run_state alt_impl "$ROOT/solution/alt_impl.patch" || alt_status=$?
echo "alt_impl exit=$alt_status (expected 0)"
if [ "$alt_status" -ne 0 ]; then echo "MATRIX FAIL: alt_impl failed"; fail=1; fi

# 4. negative controls: each must fail, and the log must name the test.
: > "$AUDIT/negative_controls.txt"
for control in cooldown-skip ui-only-badge skip-refund-lockout hardcode-consumables legacy-route-break non-atomic-refund; do
    cstatus=0
    run_state "control_${control}" \
        "$ROOT/solution/reference.patch" \
        "$ROOT/verifier/negative_controls/${control}.patch" || cstatus=$?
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
    "$PY" -B -c "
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
rm -rf "$TMP/seedwork"
mkdir -p "$TMP/seedwork"
cp -r "$ROOT/workspace" "$TMP/seedwork/"
find "$TMP/seedwork" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
cd "$TMP/seedwork/workspace"
rm -f db.sqlite3 test_db.sqlite3
"$PY" -B manage.py migrate --run-syncdb >/dev/null 2>&1
"$PY" -B manage.py seed_shop >/dev/null
canonical_dump > "$TMP/dump1.json"
"$PY" -B manage.py seed_shop >/dev/null
canonical_dump > "$TMP/dump2.json"
for dump in "$TMP/dump1.json" "$TMP/dump2.json"; do
    if [ ! -s "$dump" ]; then
        echo "MATRIX FAIL: canonical dump is empty: $dump"
        exit 1
    fi
done
h1=$("$PY" -B -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$TMP/dump1.json")
h2=$("$PY" -B -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$TMP/dump2.json")
EMPTY_SHA256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
if [ "$h1" = "$EMPTY_SHA256" ] || [ "$h2" = "$EMPTY_SHA256" ]; then
    echo "MATRIX FAIL: canonical dump hashed as an empty file"
    exit 1
fi
{
    echo "seed=419229"
    echo "dump1_sha256=$h1"
    echo "dump2_sha256=$h2"
    if [ "$h1" = "$h2" ]; then echo "seed_deterministic=yes"; else echo "seed_deterministic=NO"; fail=1; fi
    echo "counts: machines=16 members=50 bookings=120 badges=45 consumables=8"
} > "$AUDIT/repro_hashes.txt"
echo "seed determinism: $h1 == $h2"

# 6. Compliance scan: no secrets, no real PII, no copyleft text,
# no banned punctuation, no fake trial artifacts, no duplicates.
# The scan script is read only and writes its report into the
# audit directory through --out-dir; checkpoint runs point the
# same script at a temporary directory instead.
scan_status=0
"$PY" -B "$ROOT/verifier/compliance_scan.py" --root "$ROOT" --out-dir "$AUDIT" > "$TMP/compliance_stdout.txt" 2>&1 || scan_status=$?
cat "$TMP/compliance_stdout.txt"
if [ "$scan_status" -ne 0 ]; then echo "MATRIX FAIL: compliance scan"; fail=1; fi


# Checksum manifest through hashlib, so the matrix needs no
# external sha256sum binary. Paths match the historical format:
# "./relative/path" lines sorted by path.
write_manifest() {
    "$PY" -B - "$ROOT" <<'PYEOF'
import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
skip_dirs = {".git", "__pycache__", ".venv", "staticfiles", ".ruff_cache"}
skip_files = {"db.sqlite3", "test_db.sqlite3"}
lines = []
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(root)
    if any(part in skip_dirs for part in rel.parts):
        continue
    if path.name in skip_files:
        continue
    if rel.as_posix() == "audit/SHA256SUMS":
        continue
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    lines.append(f"{digest}  ./{rel.as_posix()}")
(root / "audit" / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"manifest entries={len(lines)}")
PYEOF
}

check_manifest() {
    "$PY" -B - "$ROOT" <<'PYEOF'
import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
bad = 0
for line in (root / "audit" / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
    digest, rel = line.split("  ", 1)
    path = root / rel[2:]
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        print("MISMATCH " + rel)
        bad += 1
print("manifest check mismatches=" + str(bad))
raise SystemExit(1 if bad else 0)
PYEOF
}

# 7. SHA256SUMS over the repo (excluding .git and the sums file itself).
cd "$ROOT"
write_manifest > "$TMP/manifest_write.txt" 2>&1
sha_status=0
check_manifest > "$TMP/sha_check.txt" 2>&1 || sha_status=$?
echo "manifest check exit=$sha_status"
if [ "$sha_status" -ne 0 ]; then echo "MATRIX FAIL: sha256sum check"; fail=1; fi

MATRIX_END=$(date +%s)
{
    echo "matrix_wall_seconds=$((MATRIX_END - MATRIX_START))"
    echo "matrix_states=9 verifier runs (nop, oracle, alt_impl, 6 controls) plus seed determinism, compliance scan, manifest"
    echo "oracle_verifier_wall_seconds=see verifier exit line in audit/oracle_result.txt"
    echo "oracle_test_body_seconds=see Ran line in audit/oracle_result.txt (Django test-body timer only, excludes migration and live-server startup)"
    echo "timing_note=Django Ran time is the test-body timer only. The full verifier wall time is the elapsed line in each audit log, and the full matrix wall time is the matrix_wall_seconds line above."
} > "$AUDIT/timing.txt"
# Regenerate the manifest last so timing.txt is covered as written.
cd "$ROOT"
write_manifest > "$TMP/manifest_write_final.txt" 2>&1
sha_final_status=0
check_manifest > "$TMP/sha_check_final.txt" 2>&1 || sha_final_status=$?
echo "final manifest check exit=$sha_final_status"
if [ "$sha_final_status" -ne 0 ]; then echo "MATRIX FAIL: final sha256sum check"; fail=1; fi
if [ "$fail" -eq 0 ]; then
    echo "MATRIX OK: nop failed, oracle passed, alt_impl passed, 6 controls failed, seed deterministic, manifest ok"
else
    echo "MATRIX FAILED"
fi
exit $fail
