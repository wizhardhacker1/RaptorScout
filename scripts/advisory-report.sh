#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/backend/advisory-report.json"
python3 - <<PY
import json, subprocess, datetime
from pathlib import Path

def run(cmd, cwd=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr

pip_code, pip_out, pip_err = run(["pip-audit", "-r", "requirements.txt", "-f", "json"], cwd="$ROOT/backend")
npm_code, npm_out, npm_err = run(["npm", "audit", "--omit=dev", "--json"], cwd="$ROOT/frontend")

def parse(raw, fallback):
    try:
        return json.loads(raw) if raw.strip() else fallback
    except json.JSONDecodeError:
        return {"raw": raw[-4000:], "error": fallback}

report = {
    "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
    "source": "ci-or-build",
    "pip_audit": {"exit_code": pip_code, "report": parse(pip_out, {"stderr": pip_err[-1000:]})},
    "npm_audit": {"exit_code": npm_code, "report": parse(npm_out, {"stderr": npm_err[-1000:]})},
}
Path("$OUT").write_text(json.dumps(report, indent=2), encoding="utf-8")
print("wrote", "$OUT")
PY
