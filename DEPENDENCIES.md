# External dependencies

Everything below is pinned. Direct dependencies live in
`workspace/requirements.txt`; `workspace/requirements.lock` pins
the full direct plus transitive set and is what the `Dockerfile`
installs, so a cold container build resolves nothing loosely. The
verifier needs the Python packages installed once; the container
run needs Docker and the container images. No other external
service is needed. All fixtures are synthetic.

## Runtime, direct

| Name | Version | License | Used for |
| --- | --- | --- | --- |
| Python | 3.12 | PSF-2.0 | Language runtime, Dockerfile base python:3.12-slim-bookworm |
| Django | 5.1.4 | BSD-3-Clause | Web framework, workspace/config |
| djangorestframework | 3.15.2 | BSD-3-Clause | API views in workspace/makerspace/views.py |
| whitenoise | 6.8.2 | MIT | Static files in the Django container |
| gunicorn | 23.0.0 | MIT | WSGI server in the Dockerfile |
| pg8000 | 1.31.2 | BSD-3-Clause | Pure-Python Postgres driver used by the api and verify services |
| django-pg8000 | 0.0.5 | MIT-0 | Django database backend for pg8000 |
| redis | 5.2.1 | MIT | Cache client for sessions and the health probe when REDIS_URL is set |
| postgres (container) | 16-alpine | PostgreSQL | Database service (db) in docker-compose.yml |
| redis (container) | 7.2.4-alpine | BSD-3-Clause | Cache service (cache) in docker-compose.yml |

## Test only, direct

| Name | Version | License | Used for |
| --- | --- | --- | --- |
| playwright | 1.49.1 | Apache-2.0 | Chromium UI tests in verifier/test_e2e_playwright.py |
| pytest | 8.3.4 | MIT | Test runner dependency, listed for completeness |
| Chromium | Playwright 1.49.1 bundled build | BSD-3-Clause | Browser driven by the Playwright UI tests |

## Transitive, pinned in the lock file

| Name | Version | License | Pulled in by |
| --- | --- | --- | --- |
| asgiref | 3.14.0 | BSD-3-Clause | Django |
| sqlparse | 0.6.1 | BSD-3-Clause | Django |
| tzdata | 2026.6 | Apache-2.0 | Django |
| asn1crypto | 1.5.1 | MIT | scramp |
| scramp | 1.5.0 | MIT-0 | pg8000 |
| python-dateutil | 4.0.0 | BSD-3-Clause | pg8000 |
| pytz | 2026.6 | MIT | python-dateutil |
| typing_extensions | 4.16.0 | PSF-2.0 | asgiref |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | gunicorn, pytest |
| greenlet | 3.1.1 | MIT | playwright |
| pyee | 12.0.0 | MIT | playwright |
| iniconfig | 2.3.1 | MIT | pytest |
| pluggy | 1.7.0 | MIT | pytest |

The machine-readable SPDX inventory with sources is
`audit/spdx_inventory.json`. Zero entries carry a copyleft
license.

## Setup, one time

```
python -m venv .venv
. .venv/bin/activate
pip install -r workspace/requirements.lock
python -m playwright install chromium
```

After that setup, the offline commands run with no network: the
verifier runs against SQLite in the sandbox, and the checksum
manifest covers the shipped files only. The container run
(docker compose up --build) pulls the pinned images above. In
the compose stack the api, db, cache, and verify services share
an internal backend network; api bind mounts the current
workspace read only at /app, and verify runs the behavior suite
directly with manage.py test against the current mounted code
on the real Postgres and Redis services.
