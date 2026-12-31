# License and Provenance

## License

All original code, tests, documentation, and fixtures in this
repository are released under the MIT License (see `LICENSE`).
Copyright (c) 2026 AlderForge.

## AI training, evaluation, and modification grant

The copyright holder grants an explicit, irrevocable, royalty-free
license to use this repository's contents for AI model training,
benchmarking, and evaluation, and to modify, adapt, and redistribute
the contents (including as derived benchmark tasks) under the terms
of the MIT License. There is no restriction on using this material
to train or evaluate machine learning models, and no additional
permission is needed for those uses.

## Provenance

- 100 percent original code, written for this task. No code was
  copied from any existing makerspace, booking, or university
  project, and no third-party code is vendored in.
- All fixtures are synthetic and deterministic (`seed=419229`):
  machine names are generic shop equipment, member names are
  `Member 001` style labels, and emails use the `example.invalid`
  domain. There is no real student data, no real personal data,
  no production data, and no credential of any kind.
- No campus SSO, RFID hardware, SMTP relay, or cloud account is
  involved. The stack runs fully offline: Django + SQLite in the
  sandbox, or the api, db, cache, and verify containers in
  docker-compose.yml (Postgres 16 and Redis 7 on an internal
  backend network) for reviewers with Docker.

## Dependency licenses (SPDX)

The full machine-readable inventory is `audit/spdx_inventory.json`
and covers every direct and transitive dependency pinned in
`workspace/requirements.lock`, plus the container images. Summary
of the direct runtime and test dependencies:

| Dependency | Version | SPDX license | Role |
| --- | --- | --- | --- |
| Django | 5.1.4 | BSD-3-Clause | Web framework |
| djangorestframework | 3.15.2 | BSD-3-Clause | API views |
| whitenoise | 6.8.2 | MIT | Static files |
| gunicorn | 23.0.0 | MIT | App server |
| pg8000 | 1.31.2 | BSD-3-Clause | Postgres driver (pure Python) |
| django-pg8000 | 0.0.5 | MIT-0 | Django backend for pg8000 |
| playwright | 1.49.1 | Apache-2.0 | Browser UI tests |
| pytest | 8.3.4 | MIT | Test runner support |
| redis | 5.2.1 | MIT | Cache client |
| postgres (container image) | 16-alpine | PostgreSQL License | Database server |
| redis (container image) | 7.2.4-alpine | BSD-3-Clause | Cache server |

Transitive dependencies (asgiref, sqlparse, tzdata, asn1crypto,
scramp, python-dateutil, pytz, typing_extensions, packaging,
greenlet, pyee, iniconfig, pluggy) are pinned in the lock file
and listed with their SPDX identifiers in the inventory; all of
them are permissive as well.

Zero dependencies carry a copyleft license in the pinned set. The
Postgres driver is pg8000 (BSD-3-Clause) precisely so the stack
stays copyleft-free; the common alternative driver carries a
copyleft license and is deliberately not used or pinned. Chromium, downloaded by Playwright only for the UI
test, is test tooling, not a shipped dependency of the task.

## Verification of the claims

- `audit/spdx_inventory.json` lists every pinned dependency with
  its SPDX identifier and source.
- `audit/compliance_scan.txt` records a scan with zero hits for
  secrets, zero real email addresses, zero copyleft mentions in
  the pinned dependency set, zero banned punctuation, zero fake
  trial artifacts, and zero duplicate files. The scan script is
  `verifier/compliance_scan.py` and supports `--out-dir` so
  checkpoint runs write the report to a temporary directory.
- `audit/SHA256SUMS` covers every file in the repository and
  verifies with `sha256sum -c audit/SHA256SUMS`.
