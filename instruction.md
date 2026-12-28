# Makerspace catalog: badge gating, cooldown slots, lockout refunds, consumable billing

## What you are working on

A university makerspace runs a small Django 5.1 + Postgres 16 catalog:
16 machines (CNC mills, laser cutters, 3D printers, saws, lathes,
welders), 50 members, and 120 seeded bookings. The shop has grown
past its first version and four things are now broken or missing.
Your job is to finish them inside `workspace/` while keeping the
existing catalog working exactly as it does today.

Seed the shop any time with:

```bash
python manage.py migrate
python manage.py seed_shop
```

The seed is deterministic (`seed=419229`): 16 machines, 50 members,
120 bookings, 45 badges, 8 consumables. Member names are synthetic
(`Member 001` ...) and emails use `example.invalid`, so there is no
real personal data anywhere.

## The four jobs

### 1. Badge-certification gate

Tier-2 machines (CNC mills, laser cutters, the metal lathe, welders)
may only be booked by a member holding a valid Tier-2 badge: active,
issued in the past, and not expired. A member with no badge, or an
expired badge, must get HTTP 403 from `POST /api/v1/bookings/`, and
the schedule page must show that rejection in a visible banner
(`#badge-banner`) instead of failing silently.

### 2. Cooldown slot exclusion

After a booking ends, the machine needs its cooldown before the next
job starts (30 minutes for Tier-2 machines, 15 for Tier-1). The
blocked interval for a booking is `[start_ts, end_ts + cooldown)`.
A booking that starts inside another booking's blocked interval must
get HTTP 409. A booking that starts exactly at `blocked_until` is
fine.

The race matters as much as the rule: 16 parallel POSTs for the same
slot must produce exactly one 201 and fifteen 409s, with exactly one
active booking in the database afterwards. Enforce it in the
database, not only in the view. The reference implementation uses a
Postgres `btree_gist` EXCLUDE constraint
(`migration 0002_booking_exclude.py`); an equally valid second
implementation uses a trigger plus `SELECT FOR UPDATE`
(`solution/alt_impl/`).

### 3. Supervisor maintenance lockout

`POST /api/v1/lockouts/` takes a machine, a time window, a reason,
and a supervisor name. It must atomically:

- cancel every overlapping active booking on that machine,
- refund each member the exact `Decimal(8, 2)` charge they paid
  (total refund equals the sum of the charges, 0.00 drift),
- write exactly one deterministic outbox row per cancelled booking
  (kind `lockout_refund`, ordered by booking id) so notices can be
  replayed 1:1.

Bookings on other machines, and bookings outside the window, must
survive untouched.

### 4. Consumable checkout and legacy parity

`POST /api/v1/bookings/{id}/consumables/` takes lines of
`{consumable_id, quantity}` and must keep the booking's
`material_total` in sync: the total the API returns, the total the
booking detail endpoint returns, and the total the schedule page
shows must all agree. Two PLA filament at 22.50 plus one plywood
sheet at 8.75 is 53.75, not 0.00.

While you do all of this, the legacy catalog routes must stay
exactly as they are:

- `GET /api/v1/machines/` returns the 16 machines as JSON, HTTP 200.
- `GET /machines/` renders the HTML catalog, HTTP 200.

## How to run things

```bash
# offline sandbox run (SQLite; no Docker needed)
python -m venv .venv && . .venv/bin/activate
pip install -r workspace/requirements.txt
cd workspace
python manage.py migrate
python manage.py seed_shop
python manage.py runserver

# containerized run (Postgres 16; needs Docker)
docker compose up --build

# verifier (behavior-only: API + Django test client + Playwright)
bash verifier/run_verifier.sh

# full matrix: nop fails, reference passes, alt impl passes,
# six cheating controls fail, seed hash and sha256sum checked
bash verifier/run_matrix.sh
```

## Environment notes (read before claiming a result)

The sandbox used to build this task has no Docker daemon and no
Postgres server, so the executed test evidence in `audit/` was
produced offline against SQLite: the Postgres EXCLUDE constraint
migration is a deliberate no-op on SQLite, and the per-machine
in-process lock in `bookings.py` carries the concurrency guarantee
there. The `Dockerfile` and `docker-compose.yml` reproduce the
two-container Postgres 16 deployment for reviewers with Docker;
no Docker build timings are claimed in this repo because none were
run here. The Playwright UI test runs for real when Chromium is
installed and skips itself with an explicit reason when it is not.

## What good looks like

`bash verifier/run_verifier.sh` exits 0. That means: expired and
missing badges get 403, valid badges get 201, a booking inside the
cooldown gets 409, a booking at `blocked_until` gets 201, 16
parallel posts give 1x 201 and 15x 409, a lockout refunds exactly
with 1:1 outbox rows and rolls back fully when a notice write fails, consumable totals agree across UI and API for two different quantity sets,
and both legacy catalog routes still return 200.
