#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${RAPTOR_ENV_FILE:-$ROOT/.env}"
PUBLIC_FLAG=0
UPDATE_FLAG=0
RESET_ADMIN=0
DOMAIN_FLAG=""
ADMIN_EMAIL=""
METADATA_URL="${SETUP_METADATA_URL:-http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip}"
IP_FALLBACK_URL="${SETUP_IP_FALLBACK_URL:-https://api.ipify.org}"

rand() { openssl rand -base64 48 | tr -d '\n' | tr '+/' '-_' | cut -c1-48; }
key32() { openssl rand -base64 32 | tr -d '\n'; }

die() {
  echo "$1" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./scripts/setup.sh [--public] [--domain example.com] [--admin-email you@example.com] [--reset-admin] [--update]
EOF
}

env_get() {
  local key="$1"
  local line=""
  if [[ -f "$ENV_FILE" ]]; then
    line="$(grep -E "^${key}=" "$ENV_FILE" | tail -n 1 || true)"
  fi
  printf '%s' "${line#*=}"
}

set_var() {
  local key="$1"
  local value="$2"
  local tmp line found=0
  tmp="$(mktemp "${ENV_FILE}.XXXXXX")"
  chmod 600 "$tmp"
  if [[ -f "$ENV_FILE" ]]; then
    while IFS= read -r line || [[ -n "$line" ]]; do
      if [[ "$line" == "${key}="* ]]; then
        printf '%s=%s\n' "$key" "$value" >> "$tmp"
        found=1
      else
        printf '%s\n' "$line" >> "$tmp"
      fi
    done < "$ENV_FILE"
  fi
  if [[ "$found" -eq 0 ]]; then
    printf '%s=%s\n' "$key" "$value" >> "$tmp"
  fi
  mv "$tmp" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
}

valid_domain() {
  local domain="$1"
  [[ "$domain" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$ ]] || return 1
  [[ "$domain" != *..* ]] || return 1
  return 0
}

detect_external_ip() {
  local ip=""
  if [[ -n "${SETUP_EXTERNAL_IP:-}" ]]; then
    printf '%s' "$SETUP_EXTERNAL_IP"
    return 0
  fi
  ip="$(curl -fsS -m 2 -H "Metadata-Flavor: Google" "$METADATA_URL" 2>/dev/null || true)"
  if [[ "$ip" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
    printf '%s' "$ip"
    return 0
  fi
  ip="$(curl -fsS -m 4 "$IP_FALLBACK_URL" 2>/dev/null || true)"
  ip="$(printf '%s' "$ip" | tr -d '[:space:]')"
  if [[ "$ip" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
    printf '%s' "$ip"
    return 0
  fi
  return 1
}

port_busy() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -ltn | awk '{print $4}' | grep -Eq "[:.]${port}$"
    return
  fi
  return 1
}

check_prereqs() {
  if [[ "${SETUP_SKIP_PREREQS:-}" == "1" ]]; then
    return 0
  fi
  command -v docker >/dev/null 2>&1 || die "Docker is required."
  docker compose version >/dev/null 2>&1 || die "The Docker Compose plugin is required."
  # A running install already owns 80/443. Check those ports only before a fresh install.
  if [[ "$UPDATE_FLAG" -eq 0 && "$RESET_ADMIN" -eq 0 && ! -f "$ENV_FILE" ]]; then
    if port_busy 80; then
      die "Port 80 is already in use."
    fi
    if port_busy 443; then
      die "Port 443 is already in use."
    fi
  fi
  local mem_kb disk_kb
  mem_kb="$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
  if [[ "$mem_kb" -gt 0 && "$mem_kb" -lt 4194304 ]]; then
    echo "Warning: less than 4 GB RAM is available." >&2
  fi
  disk_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
  if [[ "$disk_kb" -lt 20971520 ]]; then
    echo "Warning: less than 20 GB free disk is available." >&2
  fi
}

write_fresh_env() {
  local db_pass minio_pass jwt inbox out aes
  db_pass="$(rand)"
  minio_pass="$(rand)"
  jwt="$(rand)$(rand)"
  inbox="$(rand)"
  out="$(rand)"
  aes="$(key32)"
  umask 077
  cat > "$ENV_FILE" <<EOF
PUBLIC_HOST=localhost
PUBLIC_URL=https://localhost
PROXY_DOMAIN=inbox.raptorscout.local

POSTGRES_USER=raptorscout
POSTGRES_PASSWORD=${db_pass}
POSTGRES_DB=raptorscout
DATABASE_URL=postgresql+psycopg://raptorscout:${db_pass}@postgres:5432/raptorscout

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1

JWT_SECRET=${jwt}
JWT_ISSUER=raptorscout
SESSION_COOKIE_NAME=rs_session
CSRF_COOKIE_NAME=rs_csrf
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
ACCESS_TOKEN_MINUTES=30
SESSION_IDLE_MINUTES=30
SESSION_ABSOLUTE_HOURS=12
MFA_PENDING_MINUTES=5
LOGIN_MAX_FAILURES=5
LOGIN_LOCKOUT_MINUTES=15

ENCRYPTION_KEY_VERSION=1
ENCRYPTION_KEY_V1=${aes}
ENCRYPTION_KEY_V2=

LLM_PROVIDER=mock
LLM_API_KEY=
LLM_BASE_URL=https://api.x.ai/v1
LLM_MODEL=grok-4-1-fast-non-reasoning
LLM_FORCE_MOCK=1

MINIO_ROOT_USER=raptorscout
MINIO_ROOT_PASSWORD=${minio_pass}
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=raptorscout
MINIO_SECRET_KEY=${minio_pass}
MINIO_BUCKET=raptorscout-private
MINIO_USE_SSL=false
MINIO_PUBLIC_ENDPOINT=localhost
PRESIGN_EXPIRES_SECONDS=60

# Optional. Leave SMTP_HOST empty to require an administrator password reset.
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

INBOX_WEBHOOK_SECRET=${inbox}
INBOX_ALLOWLIST_DOMAINS=greenhouse.io,lever.co,ashbyhq.com,boards.greenhouse.io,jobs.lever.co,jobs.ashbyhq.com

IMAP_HOST=
IMAP_PORT=993
IMAP_USER=
IMAP_PASSWORD=
IMAP_SSL=true

OUTBOUND_WEBHOOK_SECRET=${out}

ENABLE_FIXTURE_SOURCE=true
FIXTURE_JOBS_PATH=/fixtures/jobs.json
DISCOVERY_INTERVAL_MINUTES=30
DEFAULT_MATCH_THRESHOLD=85
DEFAULT_DAILY_APPLY_CAP=10
PER_DOMAIN_RATE_LIMIT_PER_MINUTE=6

CADDY_ACME_EMAIL=admin@localhost
CADDY_TLS=internal
CADDY_HSTS=max-age=300
ADMIN_EMAILS=
GITHUB_REPO=wizhardhacker1/RaptorScout
APP_VERSION=1.0.0
GIT_COMMIT=unknown
ENVIRONMENT=production
EOF
  chmod 600 "$ENV_FILE"
}

apply_host_settings() {
  local host="localhost"
  local public=0
  local existing_host
  existing_host="$(env_get PUBLIC_HOST)"
  if [[ -n "$DOMAIN_FLAG" ]]; then
    host="$(printf '%s' "$DOMAIN_FLAG" | tr '[:upper:]' '[:lower:]')"
    valid_domain "$host" || die "Invalid domain: $host"
    public=1
  elif [[ "$PUBLIC_FLAG" -eq 1 ]]; then
    local ip
    ip="$(detect_external_ip)" || die "Could not detect a public IP. Pass --domain example.com."
    host="${ip}.sslip.io"
    public=1
  elif [[ -n "$existing_host" && "$existing_host" != "localhost" ]]; then
    host="$existing_host"
    public=1
  fi

  if [[ "$public" -eq 1 ]]; then
    local acme="${ADMIN_EMAIL:-$(env_get CADDY_ACME_EMAIL)}"
    [[ -n "$acme" && "$acme" != "admin@localhost" ]] || die "--admin-email is required for public TLS."
    set_var PUBLIC_HOST "$host"
    set_var PUBLIC_URL "https://${host}"
    set_var PROXY_DOMAIN "inbox.${host}"
    set_var MINIO_PUBLIC_ENDPOINT "$host"
    set_var ENABLE_FIXTURE_SOURCE "false"
    set_var LLM_FORCE_MOCK "0"
    set_var CADDY_TLS "$acme"
    set_var CADDY_HSTS '"max-age=31536000; includeSubDomains; preload"'
    set_var CADDY_ACME_EMAIL "$acme"
    set_var ADMIN_EMAILS "$acme"
  else
    set_var PUBLIC_HOST "localhost"
    set_var PUBLIC_URL "https://localhost"
    set_var PROXY_DOMAIN "inbox.raptorscout.local"
    set_var MINIO_PUBLIC_ENDPOINT "localhost"
    set_var CADDY_TLS "internal"
    set_var CADDY_HSTS "max-age=300"
    if [[ -n "$ADMIN_EMAIL" ]]; then
      set_var ADMIN_EMAILS "$ADMIN_EMAIL"
      set_var CADDY_ACME_EMAIL "$ADMIN_EMAIL"
    fi
  fi
}

reset_admin() {
  local email="${ADMIN_EMAIL:-$(env_get ADMIN_EMAILS)}"
  email="${email%%,*}"
  [[ -n "$email" ]] || die "--reset-admin needs --admin-email or ADMIN_EMAILS in .env."
  docker compose -f "$ROOT/docker-compose.yml" exec -T backend python -m app.cli reset-admin --email "$email"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --public) PUBLIC_FLAG=1 ;;
    --domain)
      shift
      DOMAIN_FLAG="${1:-}"
      [[ -n "$DOMAIN_FLAG" ]] || die "--domain needs a value"
      ;;
    --domain=*) DOMAIN_FLAG="${1#--domain=}" ;;
    --admin-email)
      shift
      ADMIN_EMAIL="${1:-}"
      [[ -n "$ADMIN_EMAIL" ]] || die "--admin-email needs a value"
      ;;
    --admin-email=*) ADMIN_EMAIL="${1#--admin-email=}" ;;
    --reset-admin) RESET_ADMIN=1 ;;
    --update) UPDATE_FLAG=1 ;;
    -h|--help) usage; exit 0 ;;
    *) die "Unknown argument: $1" ;;
  esac
  shift
done

check_prereqs

if [[ "$UPDATE_FLAG" -eq 1 ]]; then
  git -C "$ROOT" pull --ff-only
fi

if [[ ! -f "$ENV_FILE" ]]; then
  write_fresh_env
  echo "Wrote $ENV_FILE with generated secrets."
else
  echo "$ENV_FILE already exists; updating host settings only."
fi

apply_host_settings

if [[ "$RESET_ADMIN" -eq 1 ]]; then
  reset_admin
fi

if [[ "$UPDATE_FLAG" -eq 1 ]]; then
  docker compose -f "$ROOT/docker-compose.yml" build
  docker compose -f "$ROOT/docker-compose.yml" up -d
fi

echo "PUBLIC_HOST=$(env_get PUBLIC_HOST)"
echo "PUBLIC_URL=$(env_get PUBLIC_URL)"
