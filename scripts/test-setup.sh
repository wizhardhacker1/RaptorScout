#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

mkdir -p "$WORKDIR/scripts"
cp "$ROOT/scripts/setup.sh" "$WORKDIR/scripts/setup.sh"
chmod +x "$WORKDIR/scripts/setup.sh"

export SETUP_SKIP_PREREQS=1
export RAPTOR_ENV_FILE="$WORKDIR/.env"

"$WORKDIR/scripts/setup.sh"
grep -q '^PUBLIC_HOST=localhost$' "$RAPTOR_ENV_FILE"
grep -q '^CADDY_TLS=internal$' "$RAPTOR_ENV_FILE"
grep -q '^CADDY_HSTS=max-age=300$' "$RAPTOR_ENV_FILE"
grep -q '^LLM_FORCE_MOCK=1$' "$RAPTOR_ENV_FILE"
grep -q '^ENABLE_FIXTURE_SOURCE=true$' "$RAPTOR_ENV_FILE"
secret_before="$(grep '^JWT_SECRET=' "$RAPTOR_ENV_FILE")"

python3 - <<'PY' &
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Metadata-Flavor") != "Google":
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"203.0.113.10")

    def log_message(self, *_args):
        return

HTTPServer(("127.0.0.1", 18080), Handler).serve_forever()
PY
META_PID=$!
trap 'kill "$META_PID" 2>/dev/null || true; rm -rf "$WORKDIR"' EXIT
sleep 0.3

SETUP_METADATA_URL="http://127.0.0.1:18080/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip" \
  "$WORKDIR/scripts/setup.sh" --public --admin-email admin@example.com

grep -q '^PUBLIC_HOST=203.0.113.10.sslip.io$' "$RAPTOR_ENV_FILE"
grep -q '^PUBLIC_URL=https://203.0.113.10.sslip.io$' "$RAPTOR_ENV_FILE"
grep -q '^PROXY_DOMAIN=inbox.203.0.113.10.sslip.io$' "$RAPTOR_ENV_FILE"
grep -q '^MINIO_PUBLIC_ENDPOINT=203.0.113.10.sslip.io$' "$RAPTOR_ENV_FILE"
grep -q '^ENABLE_FIXTURE_SOURCE=false$' "$RAPTOR_ENV_FILE"
grep -q '^LLM_FORCE_MOCK=0$' "$RAPTOR_ENV_FILE"
grep -q '^CADDY_TLS=admin@example.com$' "$RAPTOR_ENV_FILE"
grep -q '^CADDY_ACME_EMAIL=admin@example.com$' "$RAPTOR_ENV_FILE"
grep -q 'preload' "$RAPTOR_ENV_FILE"
secret_after="$(grep '^JWT_SECRET=' "$RAPTOR_ENV_FILE")"
test "$secret_before" = "$secret_after"

"$WORKDIR/scripts/setup.sh" --domain jobs.example.com --admin-email admin@example.com
grep -q '^PUBLIC_HOST=jobs.example.com$' "$RAPTOR_ENV_FILE"
secret_final="$(grep '^JWT_SECRET=' "$RAPTOR_ENV_FILE")"
test "$secret_before" = "$secret_final"

# --reset-admin runs against an already running stack, so busy ports 80/443 must not abort it.
mkdir -p "$WORKDIR/bin"
cat > "$WORKDIR/bin/ss" <<'EOF'
#!/bin/sh
echo "LISTEN 0 4096 0.0.0.0:80 0.0.0.0:*"
echo "LISTEN 0 4096 0.0.0.0:443 0.0.0.0:*"
EOF
chmod +x "$WORKDIR/bin/ss"
cat > "$WORKDIR/bin/docker" <<'EOF'
#!/bin/sh
if [ "$1" = "compose" ] && [ "$2" = "version" ]; then
  echo "Docker Compose version v2.0.0"
  exit 0
fi
echo "docker $*" >> "${WORKDIR_DOCKER_LOG}"
exit 0
EOF
chmod +x "$WORKDIR/bin/docker"
unset SETUP_SKIP_PREREQS
export WORKDIR_DOCKER_LOG="$WORKDIR/docker.log"
reset_out="$(PATH="$WORKDIR/bin:$PATH" "$WORKDIR/scripts/setup.sh" --reset-admin --admin-email admin@example.com 2>&1)"
printf '%s\n' "$reset_out" | grep -vq 'Port 80 is already in use'
printf '%s\n' "$reset_out" | grep -vq 'Port 443 is already in use'
grep -q 'reset-admin' "$WORKDIR_DOCKER_LOG"

fresh_dir="$(mktemp -d)"
mkdir -p "$fresh_dir/scripts"
cp "$ROOT/scripts/setup.sh" "$fresh_dir/scripts/setup.sh"
chmod +x "$fresh_dir/scripts/setup.sh"
if PATH="$WORKDIR/bin:$PATH" RAPTOR_ENV_FILE="$fresh_dir/.env" "$fresh_dir/scripts/setup.sh" >"$fresh_dir/out" 2>&1; then
  echo "fresh install should refuse busy ports" >&2
  exit 1
fi
grep -q 'Port 80 is already in use' "$fresh_dir/out"
rm -rf "$fresh_dir"

echo "setup checks passed"
