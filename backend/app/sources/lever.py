from __future__ import annotations

import logging
from typing import Any

import httpx

from app.sources.base import DiscoveredJob
from app.sources.http import get_json
from app.ssrf import SSRFError


class LeverSource:
    name = "lever"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        jobs: list[DiscoveredJob] = []
        for company in prefs.get("lever_companies") or []:
            token = str(company).strip()
            if not token or "/" in token or ".." in token:
                continue
            url = f"https://api.lever.co/v0/postings/{token}?mode=json"
            try:
                payload = get_json(url)
            except (httpx.HTTPError, SSRFError, ValueError, OSError):
                logging.getLogger(__name__).warning("lever board fetch failed for %s", token)
                continue
            if not isinstance(payload, list):
                continue
            for item in payload:
                cats = item.get("categories") or {}
                loc = cats.get("location") or ""
                jobs.append(
                    DiscoveredJob(
                        source=self.name,
                        external_id=str(item.get("id")),
                        company=token,
                        title=item.get("text") or "",
                        location=loc,
                        remote="remote" in loc.lower() or (item.get("workplaceType") == "remote"),
                        url=item.get("hostedUrl") or "",
                        apply_url=item.get("applyUrl") or item.get("hostedUrl") or "",
                        description=item.get("descriptionPlain") or item.get("description") or "",
                        raw=item,
                    )
                )
        return jobs
