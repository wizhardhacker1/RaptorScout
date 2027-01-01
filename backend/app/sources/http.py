from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.ssrf import SSRFError, hostname_allowed, validate_public_url

_hits: dict[str, list[float]] = defaultdict(list)

PROVIDER_HOSTS = {
    "adzuna": ["api.adzuna.com"],
    "jooble": ["jooble.org"],
    "careerjet": ["public.api.careerjet.net"],
    "usajobs": ["data.usajobs.gov"],
    "muse": ["www.themuse.com"],
    "remotive": ["remotive.com"],
    "smartrecruiters": ["api.smartrecruiters.com"],
    "greenhouse": ["boards-api.greenhouse.io"],
    "lever": ["api.lever.co"],
    "ashby": ["api.ashbyhq.com"],
    "remoteok": ["remoteok.com"],
    "weworkremotely": ["weworkremotely.com"],
}


def fixtures_enabled() -> bool:
    settings = get_settings()
    return bool(
        settings.testing
        or os.getenv("CI")
        or os.getenv("PYTEST_CURRENT_TEST")
        or os.getenv("SOURCE_USE_FIXTURES") == "1"
    )


def fixture_dir() -> Path:
    override = os.getenv("SOURCE_FIXTURE_DIR")
    if override:
        return Path(override)
    candidates = [
        Path(__file__).resolve().parents[3] / "fixtures" / "sources",
        Path("/fixtures/sources"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def load_fixture(name: str) -> Any:
    path = fixture_dir() / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _rate_limit(url: str) -> None:
    settings = get_settings()
    host = urlparse(url).hostname or "unknown"
    now = time.time()
    window = [t for t in _hits[host] if now - t < 60]
    if len(window) >= settings.per_domain_rate_limit_per_minute:
        sleep_for = 60 - (now - window[0])
        if sleep_for > 0:
            time.sleep(min(sleep_for, 5))
        window = [t for t in _hits[host] if time.time() - t < 60]
    window.append(time.time())
    _hits[host] = window


def assert_allowed(url: str, hosts: list[str]) -> None:
    validate_public_url(url)
    if not hostname_allowed(url, hosts):
        raise SSRFError("host is not allow-listed")


def get_json(url: str, *, hosts: list[str] | None = None, headers: dict[str, str] | None = None) -> dict | list:
    if hosts:
        assert_allowed(url, hosts)
    else:
        validate_public_url(url)
    _rate_limit(url)
    req_headers = {
        "User-Agent": "RaptorScout/1.0 (+https://localhost; respectful job discovery)",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)
    with httpx.Client(timeout=20.0, follow_redirects=False, headers=req_headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()


def get_text(url: str, *, hosts: list[str]) -> str:
    assert_allowed(url, hosts)
    _rate_limit(url)
    headers = {
        "User-Agent": "RaptorScout/1.0 (+https://localhost; respectful job discovery)",
        "Accept": "application/rss+xml, application/xml, text/xml, application/json",
    }
    with httpx.Client(timeout=20.0, follow_redirects=False, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.text


def post_json(url: str, payload: dict, *, hosts: list[str], headers: dict[str, str] | None = None) -> dict | list:
    assert_allowed(url, hosts)
    _rate_limit(url)
    req_headers = {
        "User-Agent": "RaptorScout/1.0 (+https://localhost; respectful job discovery)",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if headers:
        req_headers.update(headers)
    with httpx.Client(timeout=20.0, follow_redirects=False, headers=req_headers) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()
