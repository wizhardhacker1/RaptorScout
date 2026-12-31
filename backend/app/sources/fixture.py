from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.sources.base import DiscoveredJob


class FixtureSource:
    """Local ToS-safe fixture used by smoke tests and CI. Never hits the public internet."""

    name = "fixture"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        settings = get_settings()
        if not settings.enable_fixture_source:
            return []
        path = Path(settings.fixture_jobs_path)
        if not path.exists():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
        jobs = []
        for item in data.get("jobs") or []:
            jobs.append(
                DiscoveredJob(
                    source=self.name,
                    external_id=str(item["external_id"]),
                    company=item.get("company") or "Fixture Co",
                    title=item.get("title") or "",
                    location=item.get("location") or "Remote",
                    remote=bool(item.get("remote", True)),
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    url=item.get("url") or "",
                    apply_url=item.get("apply_url") or item.get("url") or "",
                    description=item.get("description") or "",
                    raw=item,
                )
            )
        return jobs
