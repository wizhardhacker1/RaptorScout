#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_URL:-https://localhost}"
EMAIL="smoke-$(date +%s)@example.com"
PASS="CorrectHorseBattery1"
COOKIE_JAR="$(mktemp)"
CSRF=""

curl_json() {
  local method="$1" path="$2" data="${3:-}"
  if [[ -n "$data" ]]; then
    curl -sk -c "$COOKIE_JAR" -b "$COOKIE_JAR" -X "$method" "$BASE$path" \
      -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" \
      -d "$data"
  else
    curl -sk -c "$COOKIE_JAR" -b "$COOKIE_JAR" -X "$method" "$BASE$path" \
      -H "X-CSRF-Token: $CSRF"
  fi
}

echo "== health =="
curl -sk "$BASE/api/health"
echo

CSRF="$(curl -sk -c "$COOKIE_JAR" -b "$COOKIE_JAR" "$BASE/api/auth/csrf" | python3 -c 'import json,sys; print(json.load(sys.stdin)["csrf_token"])')"
echo "csrf acquired"

echo "== register =="
curl_json POST /api/auth/register "{\"email\":\"$EMAIL\",\"password\":\"$PASS\",\"full_name\":\"Smoke Pilot\"}"
echo
CSRF="$(awk '$6=="rs_csrf"{print $7}' "$COOKIE_JAR")"

echo "== mfa setup =="
SETUP="$(curl_json POST /api/auth/mfa/setup)"
echo "$SETUP" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("secret_len", len(d.get("secret","")))'
SECRET="$(echo "$SETUP" | python3 -c 'import json,sys; print(json.load(sys.stdin)["secret"])')"
CODE="$(python3 -c "import pyotp,sys; print(pyotp.TOTP(sys.argv[1]).now())" "$SECRET")"
CSRF="$(awk '$6=="rs_csrf"{print $7}' "$COOKIE_JAR")"
echo "== mfa verify-setup =="
curl_json POST /api/auth/mfa/verify-setup "{\"code\":\"$CODE\"}" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("mfa_enabled", d.get("mfa_enabled"), "codes", len(d.get("recovery_codes",[])))'
CSRF="$(awk '$6=="rs_csrf"{print $7}' "$COOKIE_JAR")"

echo "== logout/login =="
curl_json POST /api/auth/logout >/dev/null
CSRF="$(curl -sk -c "$COOKIE_JAR" -b "$COOKIE_JAR" "$BASE/api/auth/csrf" | python3 -c 'import json,sys; print(json.load(sys.stdin)["csrf_token"])')"
curl_json POST /api/auth/login "{\"email\":\"$EMAIL\",\"password\":\"$PASS\"}"
echo
CODE="$(python3 -c "import pyotp,sys; print(pyotp.TOTP(sys.argv[1]).now())" "$SECRET")"
CSRF="$(awk '$6=="rs_csrf"{print $7}' "$COOKIE_JAR")"
curl_json POST /api/auth/mfa/verify "{\"code\":\"$CODE\"}"
echo
CSRF="$(awk '$6=="rs_csrf"{print $7}' "$COOKIE_JAR")"

echo "== resume =="
curl_json PUT /api/resume '{"headline":"Senior Software Engineer","summary_html":"<p>Ships reliable systems.</p>","location":"Remote","email":"smoke@example.com","phone":"555-0100","website":"","experience":[{"title":"Senior Software Engineer","company":"Orbit","dates":"2020-2026","bullets":["Built FastAPI services"]}],"education":[{"school":"State","degree":"B.S. CS","dates":"2016"}],"skills":["python","fastapi","postgresql","typescript","docker"],"metrics":["Cut p95 latency 40%"],"behavioral_qa":[{"q":"Conflict?","a":"Align on outcomes."}]}' >/dev/null
echo "resume saved"

echo "== preferences =="
curl_json PUT /api/preferences '{"target_titles":["Senior Software Engineer"],"remote_only":true,"locations":[],"min_salary":150000,"company_blacklist":["Blacklisted Corp"],"match_threshold":85,"daily_apply_cap":10,"greenhouse_boards":[],"lever_companies":[],"ashby_boards":[],"auto_apply":false,"review_queue_enabled":true}' >/dev/null
echo "prefs saved"

echo "== discover =="
curl_json POST /api/jobs/discover
echo

echo "== tracker =="
APPS="$(curl_json GET /api/applications)"
echo "$APPS" | python3 -c 'import json,sys; apps=json.load(sys.stdin); print("count", len(apps));
[print(a["job"]["company"], a["job"]["title"], a["status"], a["match_score"], bool(a["pdf_object_key"])) for a in apps]'

APP_ID="$(echo "$APPS" | python3 -c 'import json,sys; apps=json.load(sys.stdin); m=[a for a in apps if a["job"]["company"]=="Aether Propulsion"][0]; print(m["id"])')"
echo "== pdf download $APP_ID =="
curl -sk -c "$COOKIE_JAR" -b "$COOKIE_JAR" -D - -o /tmp/smoke.pdf "$BASE/api/applications/$APP_ID/pdf/download" | head -20
file /tmp/smoke.pdf
head -c 5 /tmp/smoke.pdf; echo
echo "SMOKE_OK"
