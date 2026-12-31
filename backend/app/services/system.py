from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.ssrf import validate_public_url

GITHUB_API_HOST = "api.github.com"
_cache: dict[str, Any] = {"expires": 0.0, "payload": None}


def _read_advisory_report() -> dict[str, Any]:
    settings = get_settings()
    candidates = [
        Path(settings.advisory_report_path),
        Path(__file__).resolve().parents[2] / "advisory-report.json",
    ]
    for path in candidates:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {"status": "invalid", "path": str(path)}
    return {"status": "missing", "findings": []}


def _github_get(path: str) -> tuple[int, Any]:
    url = f"https://{GITHUB_API_HOST}{path}"
    validate_public_url(url, allowed_schemes=("https",))
    host = urlparse(url).hostname
    if host != GITHUB_API_HOST:
        raise RuntimeError("GitHub host is not allow-listed")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "RaptorScout-system"}
    with httpx.Client(timeout=5.0, follow_redirects=False, headers=headers) as client:
        resp = client.get(url)
        data: Any
        try:
            data = resp.json()
        except Exception:
            data = None
        return resp.status_code, data


def latest_github_ref() -> dict[str, Any]:
    now = time.time()
    if _cache["payload"] is not None and now < float(_cache["expires"]):
        return _cache["payload"]
    settings = get_settings()
    repo = settings.github_repo.strip().strip("/")
    payload: dict[str, Any] = {"repo": repo, "release": None, "tag": None, "error": None}
    try:
        status, data = _github_get(f"/repos/{repo}/releases/latest")
        if status == 200 and isinstance(data, dict):
            payload["release"] = {
                "tag": data.get("tag_name"),
                "name": data.get("name"),
                "html_url": data.get("html_url"),
                "published_at": data.get("published_at"),
            }
        else:
            status, tags = _github_get(f"/repos/{repo}/tags")
            if status == 200 and isinstance(tags, list) and tags:
                payload["tag"] = tags[0].get("name")
            elif status == 404:
                payload["error"] = "repository or releases not found"
            else:
                payload["error"] = f"github status {status}"
    except Exception as exc:  # noqa: BLE001
        payload["error"] = str(exc)
    _cache["payload"] = payload
    _cache["expires"] = now + 120
    return payload


def system_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "version": settings.app_version,
        "commit": settings.git_commit,
        "github": latest_github_ref(),
        "advisories": _read_advisory_report(),
        "update_command": "git pull && ./scripts/setup.sh && docker compose build && docker compose up -d",
        "notes": "Read-only status. This service does not mount the Docker socket or execute updates.",
    }
