from __future__ import annotations

import time
from collections import defaultdict
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.ssrf import validate_public_url

_hits: dict[str, list[float]] = defaultdict(list)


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


def get_json(url: str) -> dict | list:
    validate_public_url(url)
    _rate_limit(url)
    headers = {"User-Agent": "RaptorScout/1.0 (+https://localhost; respectful job discovery)", "Accept": "application/json"}
    with httpx.Client(timeout=20.0, follow_redirects=False, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()
