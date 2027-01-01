from __future__ import annotations

import logging
from typing import Any

import httpx

from app.sources.base import DiscoveredJob
from app.sources.http import get_json
from app.ssrf import SSRFError


class GreenhouseSource:
    name = "greenhouse"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        jobs: list[DiscoveredJob] = []
        for board in prefs.get("greenhouse_boards") or []:
            token = str(board).strip()
            if not token or "/" in token or ".." in token:
                continue
            url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
            try:
                payload = get_json(url)
            except (httpx.HTTPError, SSRFError, ValueError, OSError):
                logging.getLogger(__name__).warning("greenhouse board fetch failed for %s", token)
                continue
            for item in payload.get("jobs") or []:
                loc = (item.get("location") or {}).get("name") or ""
                jobs.append(
                    DiscoveredJob(
                        source=self.name,
                        external_id=str(item.get("id")),
                        company=token,
                        title=item.get("title") or "",
                        location=loc,
                        remote="remote" in loc.lower(),
                        url=item.get("absolute_url") or "",
                        apply_url=item.get("absolute_url") or "",
                        description=item.get("content") or "",
                        raw=item,
                    )
                )
        return jobs
