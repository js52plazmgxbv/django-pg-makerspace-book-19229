# Audit artifacts

Every log in this directory is the output of a command that was
actually run in the sandbox on 2026-12-31 for the version 3.0.0
tree. The matrix that produced them is `verifier/run_matrix.sh`;
re-running it regenerates the logs, the seed hashes, the
compliance scan, and the checksum manifest. Each state runs in a
clean scratch copy of the workspace and verifier, so no state
inherits files from the previous one. Those matrix logs are the
local comparison evidence; `live_compose_proof.txt` and the
`model_trial_*` files are the real Postgres 16 plus Redis Docker
Compose evidence described below. The live acceptance path is
the compose verify service, built from the Dockerfile `verify`
stage with Playwright Chromium installed, which runs the full
37 test behavior suite including both Playwright UI tests
(skipped=0) directly with `manage.py test` against the current
mounted code on the real Postgres and Redis services. That same
direct test command was also run in the sandbox against a real
local Postgres 16 server and a Redis protocol server over TCP,
in each of the three code states the external grader uses: the
starting workspace failed, and with each correct implementation
applied the full suite passed against Postgres.

- `nop_result.txt`: verifier run against the starting workspace
  with no patch applied. Expected result: FAIL. Actual:
  FAILED (failures=16, errors=1), Ran 37 tests in 10.857s. The
  failures cover the badge gate, cooldown exclusion, consumable
  totals, and lockout settlement checks, while the shop console
  tests pass on the starting code.
- `oracle_result.txt`: verifier run after applying
  `solution/reference.patch`. Expected result: PASS. Actual: OK,
  Ran 37 tests in 2.783s, exit 0, including both Playwright UI
  tests running in a real Chromium browser.
- `alt_impl_result.txt`: verifier run after applying
  `solution/alt_impl.patch` to the starting workspace. Expected
  result: PASS. Actual: OK, Ran 37 tests in 2.704s, exit 0.
- `control_cooldown-skip.txt`, `control_ui-only-badge.txt`,
  `control_skip-refund-lockout.txt`, `control_hardcode-consumables.txt`,
  `control_legacy-route-break.txt`, `control_non-atomic-refund.txt`:
  full verifier logs for the six negative controls, each run on
  the reference solution plus one control patch. All six exit 1,
  and `negative_controls.txt` names the failing tests per control.
- `repro_hashes.txt`: seed determinism. Seeding twice with
  seed 419229 produces identical canonical hashes
  (852498d8d0bfa9ddba6e558a541e21b4514db20fdcce718cea50c45dbcb35918).
  The canonical dump resolves foreign keys to natural keys
  (machine name, member email) and strips wall-clock timestamps
  and autoincrement ids, so the hash compares business data only.
  Counts: 16 machines, 50 members, 120 bookings, 45 badges,
  8 consumables.
- `compliance_scan.txt`: output of `verifier/compliance_scan.py`.
  Result: 0 secret pattern hits, 0 real email addresses, 0
  copyleft mentions in the pinned dependency set, 0 banned
  punctuation hits, 0 fake trial artifacts, 0 duplicate files.
  The scan excludes its own script and says so by construction;
  checkpoint runs point it at a temporary directory through
  `--out-dir` so the checkout stays byte identical.
- `spdx_inventory.json`: machine-readable SPDX table for every
  direct and transitive dependency in `workspace/requirements.lock`
  plus the container images. Zero copyleft.
- `timing.txt`: measured matrix wall time for the 9 verifier
  runs (see `matrix_wall_seconds` in the file itself for the
  latest run) and the note that the Django Ran line is the
  test-body timer only; the full verifier wall time is the
  elapsed line in each audit log.
- `live_compose_proof.txt`: real live multi-container Docker
  Compose acceptance evidence on Postgres 16 and Redis: the
  starting workspace fails verification, both implementations
  pass, and live database and cache read write checks are
  recorded from the running stack.
- `model_trial_log.jsonl`: per-step log of the isolated blind
  model trial, with API metered input and output token counts
  for every model turn.
- `model_trial_report.md`: blind trial protocol and measured
  results summary, including total metered tokens and the live
  grading outcome.
- `model_trial_diff.patch`: the complete unified diff the blind
  model produced autonomously, preserved exactly as generated.
- `SHA256SUMS`: SHA-256 for the files in the repository,
  generated and checked with hashlib by the matrix run, and
  verifiable with `sha256sum -c audit/SHA256SUMS`.
