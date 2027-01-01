# syntax=docker/dockerfile:1.7
FROM cgr.dev/chainguard/python:latest-dev@sha256:0344b27fa451a984894f042681f5413303fa942784a522b803306fc485a4f769 AS builder
USER root
WORKDIR /app
# Wolfi's published chromium package is 149 and fails the zero-CVE gate.
# Runtime libraries come from Wolfi; Playwright launches its own Chromium.
RUN apk add --no-cache font-liberation glib libnss nss libatk-1.0 libatk-bridge-2.0 \
        libdrm libxkbcommon libxcomposite libxdamage libxrandr libxfixes libxext \
        mesa-gbm libxshmfence alsa-lib libx11 libxcb cups-libs pango cairo gtk-3 \
        at-spi2-core libxrender libxi libudev
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt playwright==1.66.1 \
    && pip install --no-cache-dir 'setuptools>=84.1.0' \
    && playwright install chromium \
    && mkdir -p /ms-playwright \
    && cp -a /root/.cache/ms-playwright/. /ms-playwright/ \
    && python -m pip uninstall -y pip

FROM cgr.dev/chainguard/python:latest-dev@sha256:0344b27fa451a984894f042681f5413303fa942784a522b803306fc485a4f769
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PDF_RENDER_LOCAL=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    CHROMIUM_SANDBOX=1
USER root
WORKDIR /app
RUN apk add --no-cache font-liberation glib libnss nss libatk-1.0 libatk-bridge-2.0 \
        libdrm libxkbcommon libxcomposite libxdamage libxrandr libxfixes libxext \
        mesa-gbm libxshmfence alsa-lib libx11 libxcb cups-libs pango cairo gtk-3 \
        at-spi2-core libxrender libxi libudev
COPY --from=builder /usr/lib/python3.15/site-packages /usr/lib/python3.15/site-packages
COPY --from=builder /ms-playwright /ms-playwright
COPY backend/alembic.ini /app/alembic.ini
COPY backend/alembic /app/alembic
COPY backend/app /app/app
COPY fixtures /fixtures
RUN rm -rf /usr/lib/python3.15/site-packages/pip /usr/lib/python3.15/site-packages/pip-*.dist-info /usr/bin/pip /usr/bin/pip3 \
    && mkdir -p /home/appuser \
    && chown -R 10001:10001 /app /fixtures /home/appuser /ms-playwright
USER 10001
ENV HOME=/home/appuser
HEALTHCHECK --interval=20s --timeout=10s --retries=8 CMD ["python", "-m", "celery", "-A", "app.workers.celery_app", "inspect", "ping"]
ENTRYPOINT []
CMD ["python", "-m", "celery", "-A", "app.workers.celery_app", "worker", "--loglevel=INFO", "--concurrency=2"]
