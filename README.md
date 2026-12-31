# RaptorScout

RaptorScout is a containerized autonomous job-search platform. A user registers, enables TOTP MFA, completes an adaptive resume interview, and sets targeting rules. Background workers then discover jobs, tailor an ATS PDF for each match, auto-approve applications that meet the score threshold and quality checks, and track status through submit, interview, and rejection.

The stack is Caddy, Next.js, FastAPI, PostgreSQL, Redis, Celery, a Playwright worker, and MinIO. Only Caddy publishes ports.

The UI uses a split sign-in layout, a forward-swept chevron mark, mixed-case RaptorScout wordmark, and a faint small-tile honeycomb that fades toward the content. The palette stays `#0F1112`, `#181C1F`, `#22272B`, and `#FFFFFF`.

## Features

- Email/password registration with Argon2id hashes, HTTP-only session cookies, CSRF protection, and login lockout.
- TOTP MFA with an SVG QR code and hashed one-time recovery codes. MFA is required before portal credentials or auto-apply can be enabled.
- AES-256-GCM credential vault for portal passwords and user API keys, with versioned keys for rotation.
- Master resume builder: headline, rich-text summary, experience, education, skills, metrics, and a behavioral Q&A bank.
- Job preferences: target titles, remote/location rules, minimum salary, company blacklist, match threshold (default 85%), daily apply cap, and board tokens.
- Adaptive onboarding interview, O*NET occupation search, and a minor-safe job filter.
- Job discovery from a local fixture source plus Greenhouse, Lever, Ashby, Adzuna, USAJOBS, Jooble, Careerjet, Remotive, The Muse, and SmartRecruiters.
- Per-user integrations, company watchlist, source health, credential vault status, a Send to RaptorScout bookmarklet, and a bring-your-own-agent API documented in `docs/agent-api.md`.
- Hands-off auto-approve by default (threshold 85%, review floor 70%), with a review queue when the score, quality checks, or source require it. Settings also offer review-everything and never-auto-submit.
- Apply alerts, immutable master resume versions, and a hash-chained activity log with CSV export.
- Match-score explanations, duplicate-application guard, and per-user daily caps.
- Resume tailoring through an LLM provider abstraction. Development, tests, and CI use a deterministic mock and never call a paid API.
- ATS PDFs rendered by headless Chromium (`page.pdf`) from the same HTML template. JavaScript is disabled and every network request except `data:` URLs is blocked.
- Review queue: applications below the auto-approve threshold, failing a quality check, or coming from a manual source wait in **Action Required**. CAPTCHAs, unsupported forms, and blocked apply URLs also move the card to **Action Required**. There is no CAPTCHA solving or bot-detection evasion.
- Live tracker with Kanban and table views for Queued, Applied, Action Required, Interview, and Rejected. Each card links to the stored PDF.
- Interview-prep questions generated per application.
- Notification center, optional SMTP email, optional Twilio-compatible SMS, signed outbound webhooks, and a daily digest.
- Proxy inbox: HMAC-signed inbound webhook plus optional IMAP polling. Portal verification links are followed only for allowlisted domains. Interview and rejection mail updates the tracker.
- Strict Content-Security-Policy with a per-request nonce and `strict-dynamic`. Caddy sets the other security headers; Next.js is the only CSP source.
- Read-only admin **System** page and `/api/admin/system` (admin role + MFA) showing version, commit, latest GitHub release/tag, and the CI advisory report.
- Weekly grouped Dependabot updates for pip, npm, Dockerfiles, and GitHub Actions.

## Screenshots

Demo data uses fake names and `example.com` addresses. No secrets, tokens, or MFA QR codes are shown.

![Login](docs/screenshots/login.png)

![Tracker kanban](docs/screenshots/tracker.png)

![Onboarding interview](docs/screenshots/onboarding.png)

![Resume builder](docs/screenshots/resume.png)

## Architecture

```mermaid
flowchart LR
  Browser[Browser] --> Caddy[Caddy TLS and rate limit]
  Caddy --> Frontend[Next.js frontend]
  Caddy --> Backend[FastAPI backend]
  Backend --> Postgres[(PostgreSQL)]
  Backend --> Redis[(Redis)]
  Backend --> MinIO[(MinIO private PDFs)]
  Backend --> Worker[Playwright worker]
  Beat[Celery beat] --> Redis
  Worker --> Redis
  Worker --> Postgres
  Worker --> MinIO
  Worker --> Chromium[Headless Chromium]
```

Caddy terminates TLS, rate-limits `/api/*`, and proxies `/` to the frontend and `/api/*` to the backend. The API stores profiles, the encrypted vault, and the application audit trail in PostgreSQL. Generated PDFs live in a private MinIO bucket. Discovery, tailoring, apply, inbox, digest, and PDF rendering run on Celery. Beat schedules discovery, apply processing, IMAP polling, and the daily digest.

## Directory tree

```
.
├── Caddyfile
├── docker-compose.yml
├── .env.example
├── README.md
├── docs/screenshots/          # UI screenshots used by this README
├── scripts/setup.sh           # writes .env with generated secrets
├── scripts/smoke.sh           # register → MFA → resume → discovery → PDF
├── scripts/advisory-report.sh # CI/build advisory report for the System page
├── caddy/Dockerfile           # xcaddy build with the rate-limit module
├── postgres/Dockerfile        # pinned Postgres with patched gosu
├── redis/Dockerfile           # pinned Redis with apk upgrade
├── backend/                   # FastAPI, Alembic, Celery tasks
│   ├── app/
│   ├── alembic/
│   ├── tests/
│   └── Dockerfile
├── worker/Dockerfile          # Playwright Chromium worker
├── frontend/                  # Next.js App Router UI
│   ├── app/
│   ├── components/
│   ├── middleware.ts          # per-request CSP nonce
│   └── public/
├── fixtures/jobs.json         # local discovery source
└── .github/
    ├── dependabot.yml
    └── workflows/ci.yml
```

## Quick start

Requirements: Docker Engine with Compose, OpenSSL, and Git.

```bash
./scripts/setup.sh
# Optional: set ADMIN_EMAILS in .env to the address that should see the System page.
docker compose build
docker compose up -d
docker compose ps
```

`scripts/setup.sh` writes `.env` from generated secrets and refuses to overwrite an existing file. `.env.example` lists every variable: database, JWT secret, AES keys, LLM, SMTP, proxy domain, MinIO, Twilio, IMAP, and admin emails.

Open https://localhost. Caddy uses its internal CA, so the browser will warn until that CA is trusted. Postgres, Redis, MinIO, the API, worker, beat, and frontend stay on the internal bridge network.

Default discovery uses `fixtures/jobs.json` when `ENABLE_FIXTURE_SOURCE=true`. Add Greenhouse, Lever, or Ashby board tokens in preferences to query those public APIs. Auto-apply uses Playwright only for Greenhouse, Lever, and Ashby application forms.

Smoke path:

```bash
python3 -m pip install pyotp
./scripts/smoke.sh
```

The smoke script registers, completes MFA, logs in with TOTP, saves a resume and preferences, triggers fixture discovery, and downloads the tailored PDF.

## Update

The System page shows this command. The service does not mount the Docker socket and does not run updates itself.

```bash
git pull && ./scripts/setup.sh && docker compose build && docker compose up -d
```

If `.env` already exists, `scripts/setup.sh` exits without changing it. In that case run:

```bash
git pull && docker compose build && docker compose up -d
```

Set `ADMIN_EMAILS` to a comma-separated list of admin addresses, then rebuild or restart the backend so the System page is available after MFA.

## Security notes

- Passwords use Argon2id. Sessions use HTTP-only Secure SameSite JWT cookies plus a CSRF double-submit cookie.
- Portal passwords and API keys are encrypted with AES-256-GCM (`ENCRYPTION_KEY_V1` / `V2`).
- Job URLs and outbound webhooks pass an SSRF guard that blocks private, link-local, and metadata addresses.
- Rich text is sanitized with nh3. Application PDFs are private MinIO objects; downloads check ownership.
- Inbound inbox webhooks require HMAC and a timestamp. Verification links are followed only for allowlisted portal domains.
- Chromium PDF rendering disables JavaScript and blocks every request except `data:` URLs.
- Next.js middleware issues a per-request CSP nonce. `script-src` does not allow `'unsafe-inline'`.
- Images run as a numeric non-root user. Compose does not mount the Docker socket.
- LLM calls use the mock provider unless `LLM_API_KEY` is set and `LLM_FORCE_MOCK=0`. Tests and CI force the mock.
- CI runs pytest, frontend typecheck/lint/build, pip-audit, npm audit, osv-scanner, Bandit, Semgrep, gitleaks, and Trivy image scans.

## Known limits

- Live job-board APIs are implemented but were not exercised against production boards in this environment. Tests and CI use recorded fixtures. Greenhouse, Lever, and Ashby boards skew toward technology roles.
- SMTP, Twilio-compatible SMS, and IMAP are implemented and stay inactive until those credentials are configured. They were not exercised against live providers.
- Auto-apply stops at CAPTCHAs and unsupported form steps and asks the user to finish the application.
- The GitHub release lookup on the System page calls only `api.github.com`. If that host resolves to a private or metadata address, the page shows the SSRF error and the rest of the status payload still loads.
- Caddy's local certificate is issued by its internal CA.

## Tests

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m playwright install chromium && .venv/bin/pytest
cd frontend && npm ci && npm run typecheck && npm run lint && npm run build
```
