# External dependencies

Everything below is pinned. The verifier needs the Python packages
installed once; the container run needs Docker and the two images.
No other external service is needed. All fixtures are synthetic.

## Runtime

| Name | Version | License | Used for |
| Python | 3.12 | PSF-2.0 | Language runtime, Dockerfile base python:3.12-slim |
| Django | 5.1.4 | BSD-3-Clause | Web framework, workspace/config |
| djangorestframework | 3.15.2 | BSD-3-Clause | API views in workspace/makerspace/views.py |
| whitenoise | 6.8.2 | MIT | Static files in the Django container |
| gunicorn | 23.0.0 | MIT | WSGI server in the Dockerfile |
| pg8000 | 1.31.8 | BSD-3-Clause | Pure-Python Postgres driver |
| django-pg8000 | 0.0.5 | MIT | Django database backend for pg8000 |
| postgres | 16-alpine | PostgreSQL | Database container in docker-compose.yml |

## Test only

| Name | Version | License | Used for |
| playwright | 1.49.1 | Apache-2.0 | Chromium UI tests in verifier/test_e2e_playwright.py |
| pytest | 8.3.4 | MIT | Test runner dependency, listed for completeness |
| Chromium | Playwright 1.49.1 bundled build | BSD-3-Clause | Browser driven by the Playwright UI tests |

## Setup, one time

```
python -m venv .venv
. .venv/bin/activate
pip install -r workspace/requirements.txt
python -m playwright install chromium
```

After that setup, the Clone and verify commands in the delivery
report run with no network: the verifier runs against SQLite in
the sandbox, and sha256sum checks the shipped files only.
The container run (docker compose up --build) pulls the two
pinned images above and needs Docker, which the sandbox used
to build this task does not have, so no container timing is
claimed in this repository.
