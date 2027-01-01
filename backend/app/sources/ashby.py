from __future__ import annotations

import logging
from typing import Any

import httpx

from app.sources.base import DiscoveredJob
from app.sources.http import get_json
from app.ssrf import SSRFError


class AshbySource:
    name = "ashby"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        jobs: list[DiscoveredJob] = []
        for board in prefs.get("ashby_boards") or []:
            token = str(board).strip()
            if not token or "/" in token or ".." in token:
                continue
            url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
            try:
                payload = get_json(url)
            except (httpx.HTTPError, SSRFError, ValueError, OSError):
                logging.getLogger(__name__).warning("ashby board fetch failed for %s", token)
                continue
            for item in payload.get("jobs") or []:
                loc = item.get("location") or ""
                jobs.append(
                    DiscoveredJob(
                        source=self.name,
                        external_id=str(item.get("id") or item.get("jobId") or item.get("title")),
                        company=token,
                        title=item.get("title") or "",
                        location=loc,
                        remote=bool(item.get("isRemote")) or "remote" in loc.lower(),
                        url=item.get("jobUrl") or "",
                        apply_url=item.get("applyUrl") or item.get("jobUrl") or "",
                        description=item.get("descriptionPlain") or item.get("descriptionHtml") or "",
                        raw=item,
                    )
                )
        return jobs
