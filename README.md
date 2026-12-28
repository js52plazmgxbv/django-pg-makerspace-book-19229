# Django + Postgres makerspace booking task

A complete B5 functional-development benchmark task: extend a
two-container Django 5.1 + Postgres 16 university makerspace catalog
with badge-certification gating, cooldown slot exclusion, supervisor
lockout refunds, and consumable billing, while keeping the legacy
machine catalog routes intact.

## What is in the box

- `task.yaml` and `instruction.md`: the task statement and the
  solver instructions, including the exact acceptance criteria.
- `workspace/`: the initial Django project. Baseline state: the
  booking service has no badge check, ignores the machine cooldown,
  the lockout cancels without refunding, and consumable lines never
  update the booking total. Deterministic seed (`seed=419229`):
  16 machines, 50 members, 120 bookings, 45 badges, 8 consumables.
- `solution/solve.sh` and `solution/reference.patch`: the reference
  solution. Badge gate (403), cooldown-aware exclusion backed by a
  Postgres `btree_gist` EXCLUDE constraint, atomic lockout refunds
  with exact `Decimal(8, 2)` math and 1:1 outbox rows, consumable
  totals synced across UI and API.
- `solution/alt_impl/`: a second, distinct valid implementation
  (trigger + `SELECT FOR UPDATE`, no `btree_gist`) that passes the
  same behavior-only verifier.
- `verifier/`: `run_verifier.sh` plus behavior-only Django API
  tests, lockout tests, and a Playwright UI test. `run_matrix.sh`
  runs the full matrix: nop fails, reference passes, alt impl
  passes, six cheating controls fail.
- `audit/`: real executed logs from the matrix run, the SPDX
  inventory, the compliance scan, seed hashes, `timing.txt`, and `SHA256SUMS`.
- `DEPENDENCIES.md`: the explicit pinned external dependency list.
- `Dockerfile` and `docker-compose.yml`: offline two-container
  Django + Postgres 16 deployment. All pinned dependencies are
  permissive (zero copyleft); see `LICENSE_AND_PROVENANCE.md`.

## Quick start

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r workspace/requirements.txt
cd workspace
python manage.py migrate
python manage.py seed_shop
python manage.py runserver
```

Then open `http://127.0.0.1:8000/machines/` and
`http://127.0.0.1:8000/schedule/`.

```bash
# apply the reference solution
bash solution/solve.sh

# run the verifier
bash verifier/run_verifier.sh

# run the whole matrix (nop / oracle / alt / controls / hashes)
bash verifier/run_matrix.sh
```

## Environment honesty note

This task was built and verified in a sandbox with no Docker
daemon and no Postgres server, so the executed evidence in
`audit/` was produced offline against SQLite. The Postgres
EXCLUDE migration is a deliberate no-op on SQLite, and the
per-machine in-process lock in `bookings.py` carries the
concurrency guarantee there. The `Dockerfile` and
`docker-compose.yml` reproduce the two-container Postgres 16
deployment for reviewers with Docker. No Docker build timings are
claimed anywhere in this repo because none were run here. The
Playwright UI test runs for real when Chromium is installed and
skips itself with an explicit reason when it is not.

## License

MIT, with an explicit AI training, evaluation, and modification
grant. See `LICENSE` and `LICENSE_AND_PROVENANCE.md`.
