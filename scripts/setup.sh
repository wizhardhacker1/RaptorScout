#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/.env"

rand() { openssl rand -base64 48 | tr -d '\n' | tr '+/' '-_' | cut -c1-48; }
key32() { openssl rand -base64 32 | tr -d '\n'; }

if [[ -f "$ENV_FILE" ]]; then
  echo ".env already exists; refusing to overwrite. Delete it first if you want a fresh file."
  exit 1
fi

DB_PASS="$(rand)"
MINIO_PASS="$(rand)"
JWT="$(rand)$(rand)"
INBOX="$(rand)"
OUT="$(rand)"
AES="$(key32)"

cat > "$ENV_FILE" <<EOF
PUBLIC_HOST=localhost
PUBLIC_URL=https://localhost
PROXY_DOMAIN=inbox.raptorscout.local

POSTGRES_USER=raptorscout
POSTGRES_PASSWORD=${DB_PASS}
POSTGRES_DB=raptorscout
DATABASE_URL=postgresql+psycopg://raptorscout:${DB_PASS}@postgres:5432/raptorscout

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1

JWT_SECRET=${JWT}
JWT_ISSUER=raptorscout
SESSION_COOKIE_NAME=rs_session
CSRF_COOKIE_NAME=rs_csrf
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
ACCESS_TOKEN_MINUTES=30
MFA_PENDING_MINUTES=5
LOGIN_MAX_FAILURES=5
LOGIN_LOCKOUT_MINUTES=15

ENCRYPTION_KEY_VERSION=1
ENCRYPTION_KEY_V1=${AES}
ENCRYPTION_KEY_V2=

LLM_PROVIDER=mock
LLM_API_KEY=
LLM_BASE_URL=https://api.x.ai/v1
LLM_MODEL=grok-4-1-fast-non-reasoning
LLM_FORCE_MOCK=1

MINIO_ROOT_USER=raptorscout
MINIO_ROOT_PASSWORD=${MINIO_PASS}
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=raptorscout
MINIO_SECRET_KEY=${MINIO_PASS}
MINIO_BUCKET=raptorscout-private
MINIO_USE_SSL=false
MINIO_PUBLIC_ENDPOINT=localhost
PRESIGN_EXPIRES_SECONDS=60

SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=noreply@raptorscout.local
SMTP_STARTTLS=true

TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_FROM_NUMBER=
TWILIO_API_BASE=https://api.twilio.com

INBOX_WEBHOOK_SECRET=${INBOX}
INBOX_ALLOWLIST_DOMAINS=greenhouse.io,lever.co,ashbyhq.com,boards.greenhouse.io,jobs.lever.co,jobs.ashbyhq.com

IMAP_HOST=
IMAP_PORT=993
IMAP_USER=
IMAP_PASSWORD=
IMAP_SSL=true

OUTBOUND_WEBHOOK_SECRET=${OUT}

ENABLE_FIXTURE_SOURCE=true
FIXTURE_JOBS_PATH=/fixtures/jobs.json
DISCOVERY_INTERVAL_MINUTES=30
DEFAULT_MATCH_THRESHOLD=85
DEFAULT_DAILY_APPLY_CAP=10
PER_DOMAIN_RATE_LIMIT_PER_MINUTE=6

CADDY_ACME_EMAIL=admin@localhost
ADMIN_EMAILS=
GITHUB_REPO=wizhardhacker1/RaptorScout
APP_VERSION=1.0.0
GIT_COMMIT=unknown
ENVIRONMENT=production
EOF

chmod 600 "$ENV_FILE"
echo "Wrote $ENV_FILE with generated secrets."
