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

echo "setup checks passed"
