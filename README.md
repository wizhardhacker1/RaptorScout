# RaptorScout

Production-oriented, containerized autonomous AI headhunter and hands-off job application platform. Users register with mandatory MFA before portal credentials or auto-apply, store a master resume, set targeting rules, and let workers discover jobs, tailor ATS PDFs, and track applications.

## Directory tree

```
.
├── Caddyfile
├── docker-compose.yml
├── .env.example
├── scripts/setup.sh
├── scripts/smoke.sh
├── caddy/Dockerfile          # xcaddy + rate-limit module
├── postgres/Dockerfile       # pinned Postgres + patched gosu
├── redis/Dockerfile          # pinned Redis + apk upgrade
├── backend/                  # FastAPI, Alembic, Celery tasks
│   ├── app/
│   ├── alembic/
│   ├── tests/
│   └── Dockerfile
├── worker/Dockerfile         # Playwright worker
├── frontend/                 # Next.js App Router UI
├── fixtures/jobs.json        # local discovery source for smoke/CI
└── .github/workflows/ci.yml
```

## Run locally

```bash
./scripts/setup.sh
docker compose build
docker compose up -d
docker compose ps
```

Open https://localhost (Caddy internal TLS; browsers will warn on the local CA). Only Caddy publishes ports 80/443. Postgres, Redis, MinIO, API, worker, beat, and frontend stay on the internal bridge network.

Default discovery uses `fixtures/jobs.json` when `ENABLE_FIXTURE_SOURCE=true`. Public Greenhouse, Lever, and Ashby board APIs are used when you add board tokens in preferences. Auto-apply uses Playwright only for Greenhouse/Lever/Ashby forms. CAPTCHAs and unsupported steps move the card to **Action Required**. There is no CAPTCHA solving or bot-detection evasion.

LLM calls use a deterministic mock unless `LLM_API_KEY` is set **and** `LLM_FORCE_MOCK=0`. Tests and CI force the mock and never spend tokens.

## Smoke path

```bash
python3 -m pip install pyotp
./scripts/smoke.sh
```

The smoke script registers, completes MFA, logs in with TOTP, saves a resume and preferences, triggers fixture discovery, and downloads the tailored PDF.

## Security notes

- Passwords: argon2id. Sessions: HTTP-only Secure SameSite JWT cookies plus CSRF double-submit.
- Portal passwords and API keys: AES-256-GCM, key-versioned (`ENCRYPTION_KEY_V1` / `V2`).
- Job URLs and outbound webhooks: SSRF guard blocks private, link-local, and metadata addresses.
- Rich text is sanitized with nh3. Application PDFs are private MinIO objects; downloads check ownership.
- Inbound inbox webhooks require HMAC + timestamp. Verification links are followed only for allowlisted portal domains.

## Tests

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/pytest
cd frontend && npm ci && npm run typecheck && npm run lint && npm run build
```
