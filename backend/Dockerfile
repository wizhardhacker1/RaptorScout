# syntax=docker/dockerfile:1.7
FROM python:3.15-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017 AS base

ARG GIT_COMMIT=unknown
ARG APP_VERSION=1.0.0
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GIT_COMMIT=${GIT_COMMIT} \
    APP_VERSION=${APP_VERSION}

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
        curl nodejs npm \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir 'setuptools>=84.1.0' \
    && python -m pip uninstall -y pip
RUN npm install --omit=dev sharp@0.35.6 && npm cache clean --force

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY advisory-report.json ./advisory-report.json

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=8 CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
