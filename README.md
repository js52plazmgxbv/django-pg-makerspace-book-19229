# Django + Postgres makerspace booking task

A complete B5 functional-development benchmark task at version
3.0.0: extend a Django 5.1 + Postgres 16 + Redis 7 university
makerspace catalog with badge-certification gating, cooldown slot
exclusion, supervisor lockout refunds, and consumable billing,
while keeping the legacy machine catalog routes intact.

## What is in the box

- `task.yaml` and `instruction.md`: the task statement and the
  solver instructions, including the exact acceptance criteria
  and the runtime stack contract.
- `workspace/`: the starting Django project, with the machine
  catalog, member directory, schedule, dashboard, reporting,
  exports, search, and notice console. Deterministic seed
  (`seed=419229`): 16 machines, 50 members, 120 bookings,
  45 badges, 8 consumables. Direct dependencies are pinned in
  `workspace/requirements.txt`; the full direct plus transitive
  set is pinned in `workspace/requirements.lock`.
- `solution/solve.sh` with `solution/reference.patch` and
  `solution/alt_impl.patch`: two distinct correct implementations
  of the four jobs. The second one is applied with
  `ALT=1 bash solution/solve.sh`. Both pass the same behavior-only
  verifier, and both patches apply cleanly to the starting
  workspace.
- `verifier/`: `run_verifier.sh` plus behavior-only Django API
  tests, lockout tests, shop console tests, boundary tests, and a
  Playwright UI test. `run_matrix.sh` runs the full matrix: the
  starting workspace fails, the reference passes, the alternate
  implementation passes, and six negative controls fail.
  `compliance_scan.py` is the read only scan for secrets, real
  personal data, copyleft mentions, banned punctuation, fake
  trial artifacts, and duplicate files; it writes its report only
  where `--out-dir` points.
- `milestones/` and `checkpoints/`: four milestone checkpoints in
  dependency order (`milestones/DAG.json`). Each
  `checkpoints/m*/verify.sh` runs that milestone's behavior tests
  plus the compliance scan with all output in a temporary
  directory, so a checkpoint run never dirties the checkout.
- `audit/`: real executed logs from the matrix run, the SPDX
  inventory covering direct and transitive dependencies, the
  compliance scan, seed hashes, `timing.txt`, and `SHA256SUMS`.
- `DEPENDENCIES.md`: the explicit pinned external dependency list.
- `Dockerfile` and `docker-compose.yml`: four services on an
  internal backend network. `api` runs Django under Gunicorn and
  reaches `db` (Postgres 16, through the pinned pg8000 driver and
  django-pg8000 backend) and `cache` (Redis 7, through the pinned
  redis client; sessions and the health probe use it), and bind
  mounts `./workspace` read only at `/app`, the image working
  directory, so it always serves the current workspace code. `verify` mounts the
  repository read only and runs the full behavior suite directly
  with `manage.py test` against the current mounted code, on the
  real Postgres and Redis services, applying no patch itself.
  The image is built from `workspace/requirements.lock`
  and contains only `workspace/`; verifier, solution, checkpoint,
  milestone, and audit material is excluded by `.dockerignore`.
  All pinned dependencies are permissive (zero copyleft); see
  `LICENSE_AND_PROVENANCE.md`.

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r workspace/requirements.lock
cd workspace
python manage.py migrate
python manage.py seed_shop
python manage.py runserver
```

Then open `http://127.0.0.1:8000/machines/`,
`http://127.0.0.1:8000/schedule/`, and
`http://127.0.0.1:8000/dashboard/`.

```bash
# apply the reference solution
bash solution/solve.sh

# or apply the alternate implementation
ALT=1 bash solution/solve.sh

# run the verifier
bash verifier/run_verifier.sh

# run the whole matrix (nop / oracle / alt / controls / hashes)
bash verifier/run_matrix.sh

# live verification: manage.py test on the current mounted code
docker compose run --rm verify
```

## Environment note

Evidence in `audit/` comes in two kinds. `live_compose_proof.txt`
and the `model_trial_*` files are real Postgres 16 plus Redis
Docker Compose evidence: live multi-container acceptance and an
isolated blind model trial with API metered token counts.
`verifier/run_matrix.sh` produces the local comparison matrix
logs. The live acceptance path is the compose stack, whose
verify service runs the behavior suite directly with
`manage.py test` against the current mounted code on the real
Postgres and Redis services, while the api service serves that
same mounted code through its read only workspace bind mount.
The Playwright UI test runs for real when Chromium is installed
and skips itself with an explicit reason when it is not.

## License

MIT, with an explicit AI training, evaluation, and modification
grant. See `LICENSE` and `LICENSE_AND_PROVENANCE.md`.
