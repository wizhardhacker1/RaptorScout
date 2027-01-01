# syntax=docker/dockerfile:1.7
FROM mcr.microsoft.com/playwright/python:v1.66.1-resolute@sha256:ac14e069cc879c3cbefb2036ca24d44168cb3b260f06e2c7bb3a3e7ddc32e36c

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PDF_RENDER_LOCAL=1

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf-2.0-0 fonts-liberation curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser || true

WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --break-system-packages --no-cache-dir -r requirements.txt playwright==1.66.1 \
    && pip install --break-system-packages --no-cache-dir 'virtualenv>=21.14.9' 'setuptools>=84.1.0' \
    && playwright install chromium \
    && python -m pip uninstall -y pip

COPY backend/alembic.ini /app/alembic.ini
COPY backend/alembic /app/alembic
COPY backend/app /app/app
COPY fixtures /fixtures

RUN chown -R 10001:10001 /app /fixtures /ms-playwright || true
USER 10001
HEALTHCHECK --interval=20s --timeout=10s --retries=8 CMD celery -A app.workers.celery_app inspect ping -d celery@$HOSTNAME || exit 1
CMD ["celery", "-A", "app.workers.celery_app", "worker", "--loglevel=INFO", "--concurrency=2"]
