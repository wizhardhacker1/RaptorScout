# syntax=docker/dockerfile:1.7
FROM cgr.dev/chainguard/node:latest-dev@sha256:f8dbf15b171ea2c0f61644c96c88495a2156d8a99f3934c6e74354ede6822733 AS sharp
USER root
WORKDIR /sharp
RUN npm install --omit=dev sharp@0.35.6 && npm cache clean --force

FROM cgr.dev/chainguard/node:latest@sha256:4eef2a4d269ab7542d602502fc2ddbbf654f0a4420ece4f09795378bd83ef76f AS node

FROM cgr.dev/chainguard/python:latest-dev@sha256:0344b27fa451a984894f042681f5413303fa942784a522b803306fc485a4f769 AS builder
USER root
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir 'setuptools>=84.1.0' \
    && python -m pip uninstall -y pip

FROM cgr.dev/chainguard/python:latest@sha256:174707db8b69d8d79493270fadcff3f3b9b687ea59c8915e80f3cfc30cff71d3

ARG GIT_COMMIT=unknown
ARG APP_VERSION=1.0.0
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GIT_COMMIT=${GIT_COMMIT} \
    APP_VERSION=${APP_VERSION} \
    PATH="/usr/bin:${PATH}"

USER root
WORKDIR /app
COPY --from=builder /usr/lib/python3.15/site-packages /usr/lib/python3.15/site-packages
COPY --from=node /usr/bin/node /usr/bin/node
COPY --from=node /usr/lib/libz.so.1 /usr/lib/libz.so.1
COPY --from=node /usr/lib/libuv.so.1 /usr/lib/libuv.so.1
COPY --from=node /usr/lib/libbrotlidec.so.1 /usr/lib/libbrotlidec.so.1
COPY --from=node /usr/lib/libbrotlienc.so.1 /usr/lib/libbrotlienc.so.1
COPY --from=node /usr/lib/libcares.so.2 /usr/lib/libcares.so.2
COPY --from=node /usr/lib/libnghttp2.so.14 /usr/lib/libnghttp2.so.14
COPY --from=node /usr/lib/libcrypto.so.4 /usr/lib/libcrypto.so.4
COPY --from=node /usr/lib/libssl.so.4 /usr/lib/libssl.so.4
COPY --from=node /usr/lib/libicui18n.so.79 /usr/lib/libicui18n.so.79
COPY --from=node /usr/lib/libicuuc.so.79 /usr/lib/libicuuc.so.79
COPY --from=node /usr/lib/libicudata.so.79 /usr/lib/libicudata.so.79
COPY --from=node /usr/lib/libbrotlicommon.so.1 /usr/lib/libbrotlicommon.so.1
COPY --from=node /usr/lib/libstdc++.so.6 /usr/lib/libstdc++.so.6
COPY --from=sharp /sharp/node_modules /app/node_modules
COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY advisory-report.json ./advisory-report.json

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=8 CMD ["python", "-m", "app.healthcheck"]
ENTRYPOINT []
CMD ["python", "-m", "app.boot"]
