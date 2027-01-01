"""Public remote job feeds. CI reads recorded fixtures and does not call these sites."""

from __future__ import annotations

import html
import re
from typing import Any

from app.sources.base import DiscoveredJob
from app.sources.http import PROVIDER_HOSTS, fixtures_enabled, get_json, get_text, load_fixture

WWR_FEEDS = (
    "https://weworkremotely.com/remote-jobs.rss",
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-customer-support-jobs.rss",
)
MAX_JOBS = 25


def _job(**kwargs: Any) -> DiscoveredJob:
    return DiscoveredJob(**kwargs)


class RemoteOkSource:
    name = "remoteok"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        payload = load_fixture("remoteok") if fixtures_enabled() else get_json(
            "https://remoteok.com/api", hosts=PROVIDER_HOSTS["remoteok"]
        )
        jobs = []
        for item in payload if isinstance(payload, list) else []:
            if not isinstance(item, dict) or not item.get("id") or not item.get("position"):
                continue
            listing = item.get("url") or f"https://remoteok.com/remote-jobs/{item.get('id')}"
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("id")),
                    company=item.get("company") or "",
                    title=item.get("position") or "",
                    location=item.get("location") or "Remote",
                    remote=True,
                    url=listing,
                    apply_url=item.get("apply_url") or listing,
                    description=item.get("description") or "",
                    raw={"attribution": "Remote OK", "listing_url": listing, **item},
                )
            )
            if len(jobs) >= MAX_JOBS:
                break
        return jobs


def _tag(block: str, name: str) -> str:
    match = re.search(rf"<{name}[^>]*>(.*?)</{name}>", block, re.I | re.S)
    if not match:
        return ""
    text = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", match.group(1), flags=re.S)
    return html.unescape(text).strip()


def _rss_items(xml_text: str) -> list[dict[str, str]]:
    items = []
    for block in re.findall(r"<item\b[^>]*>.*?</item>", xml_text or "", re.I | re.S):
        link = _tag(block, "link")
        items.append(
            {
                "title": _tag(block, "title"),
                "link": link,
                "description": _tag(block, "description"),
                "guid": _tag(block, "guid") or link,
            }
        )
    return items


class WeWorkRemotelySource:
    name = "weworkremotely"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        if fixtures_enabled():
            xml_text = (load_fixture("weworkremotely") or {}).get("rss") or ""
            feeds = [xml_text]
        else:
            feeds = [get_text(url, hosts=PROVIDER_HOSTS["weworkremotely"]) for url in WWR_FEEDS]
        jobs = []
        seen = set()
        for xml_text in feeds:
            for item in _rss_items(xml_text):
                link = item["link"]
                if not link or link in seen:
                    continue
                seen.add(link)
                title = item["title"]
                company = ""
                role = title
                if ":" in title:
                    company, role = [part.strip() for part in title.split(":", 1)]
                jobs.append(
                    _job(
                        source=self.name,
                        external_id=item["guid"] or link,
                        company=company,
                        title=role or title,
                        location="Remote",
                        remote=True,
                        url=link,
                        apply_url=link,
                        description=re.sub(r"<[^>]+>", " ", item["description"]),
                        raw={"attribution": "We Work Remotely", "listing_url": link},
                    )
                )
                if len(jobs) >= MAX_JOBS:
                    return jobs
        return jobs
