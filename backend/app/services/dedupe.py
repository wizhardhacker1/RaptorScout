from __future__ import annotations

import re
from urllib.parse import urlparse, urlunparse


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def canonical_url(url: str) -> str:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    path = re.sub(r"/+$", "", parsed.path or "")
    return urlunparse(("https", host, path, "", "", ""))


def canonical_key(company: str, title: str, location: str, url: str = "") -> str:
    canon = canonical_url(url)
    if canon and canon != "https://":
        return f"url:{canon}"
    return f"job:{normalize_text(company)}|{normalize_text(title)}|{normalize_text(location)}"
