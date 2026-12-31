FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY workspace/requirements.txt /app/requirements.txt
COPY workspace/requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir -r /app/requirements.lock \
    && python -B -c "import django_pg8000, pg8000, redis; print('drivers ok', pg8000.__version__, redis.__version__)"

COPY workspace/ /app/

RUN python -B manage.py collectstatic --noinput \
    && adduser --disabled-password --gecos "" shop \
    && chown -R shop:shop /app
USER shop

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=4 \
    CMD python -B -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/', timeout=4)"

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2"]

FROM runtime AS verify
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    DEBIAN_FRONTEND=noninteractive
RUN python -B -m playwright install --with-deps chromium \
    && chown -R shop:shop /ms-playwright
USER shop
