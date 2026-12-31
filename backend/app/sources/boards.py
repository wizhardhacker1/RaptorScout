from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from app.sources.base import DiscoveredJob
from app.sources.http import PROVIDER_HOSTS, fixtures_enabled, get_json, load_fixture, post_json


def _job(**kwargs: Any) -> DiscoveredJob:
    return DiscoveredJob(**kwargs)


class RemotiveSource:
    name = "remotive"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        payload = load_fixture("remotive") if fixtures_enabled() else get_json(
            "https://remotive.com/api/remote-jobs?limit=20", hosts=PROVIDER_HOSTS["remotive"]
        )
        jobs = []
        for item in payload.get("jobs") or []:
            loc = item.get("candidate_required_location") or "Remote"
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("id")),
                    company=item.get("company_name") or "",
                    title=item.get("title") or "",
                    location=loc,
                    remote=True,
                    url=item.get("url") or "",
                    apply_url=item.get("url") or "",
                    description=item.get("description") or "",
                    raw={"attribution": "Remotive", **item},
                )
            )
        return jobs


class MuseSource:
    name = "muse"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        key = (prefs.get("keys") or {}).get("muse", {}).get("api_key") or ""
        if fixtures_enabled():
            payload = load_fixture("muse")
        else:
            query = {"page": 1, "descending": "true"}
            if key:
                query["api_key"] = key
            payload = get_json(
                "https://www.themuse.com/api/public/jobs?" + urlencode(query),
                hosts=PROVIDER_HOSTS["muse"],
            )
        jobs = []
        for item in payload.get("results") or []:
            loc = ", ".join(x.get("name") or "" for x in (item.get("locations") or []))
            url = ((item.get("refs") or {}).get("landing_page")) or ""
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("id")),
                    company=((item.get("company") or {}).get("name")) or "",
                    title=item.get("name") or "",
                    location=loc,
                    remote="remote" in loc.lower() or "flexible" in loc.lower(),
                    url=url,
                    apply_url=url,
                    description=item.get("contents") or "",
                    raw={"attribution": "The Muse", **item},
                )
            )
        return jobs


class AdzunaSource:
    name = "adzuna"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        keys = (prefs.get("keys") or {}).get("adzuna") or {}
        if fixtures_enabled():
            payload = load_fixture("adzuna")
        elif keys.get("app_id") and keys.get("app_key"):
            query = urlencode(
                {
                    "app_id": keys["app_id"],
                    "app_key": keys["app_key"],
                    "results_per_page": 10,
                    "what": " ".join(prefs.get("target_titles") or ["engineer"]),
                }
            )
            payload = get_json(
                f"https://api.adzuna.com/v1/api/jobs/us/search/1?{query}",
                hosts=PROVIDER_HOSTS["adzuna"],
            )
        else:
            return []
        jobs = []
        for item in payload.get("results") or []:
            loc = ((item.get("location") or {}).get("display_name")) or ""
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("id")),
                    company=((item.get("company") or {}).get("display_name")) or "",
                    title=item.get("title") or "",
                    location=loc,
                    remote="remote" in loc.lower(),
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    url=item.get("redirect_url") or "",
                    apply_url=item.get("redirect_url") or "",
                    description=item.get("description") or "",
                    raw={"attribution": "Adzuna", **item},
                )
            )
        return jobs


class UsaJobsSource:
    name = "usajobs"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        keys = (prefs.get("keys") or {}).get("usajobs") or {}
        if fixtures_enabled():
            payload = load_fixture("usajobs")
        elif keys.get("api_key") and keys.get("email"):
            keyword = " ".join(prefs.get("target_titles") or ["jobs"])
            payload = get_json(
                "https://data.usajobs.gov/api/search?" + urlencode({"ResultsPerPage": 10, "Keyword": keyword}),
                hosts=PROVIDER_HOSTS["usajobs"],
                headers={"Authorization-Key": keys["api_key"], "User-Agent": keys["email"]},
            )
        else:
            return []
        jobs = []
        for item in ((payload.get("SearchResult") or {}).get("SearchResultItems")) or []:
            desc = item.get("MatchedObjectDescriptor") or {}
            pay = (desc.get("PositionRemuneration") or [{}])[0]
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("MatchedObjectId")),
                    company=desc.get("OrganizationName") or "",
                    title=desc.get("PositionTitle") or "",
                    location=desc.get("PositionLocationDisplay") or "",
                    remote="remote" in (desc.get("PositionLocationDisplay") or "").lower(),
                    salary_min=int(float(pay.get("MinimumRange") or 0)) or None,
                    salary_max=int(float(pay.get("MaximumRange") or 0)) or None,
                    url=desc.get("PositionURI") or "",
                    apply_url=desc.get("PositionURI") or "",
                    description=((desc.get("UserArea") or {}).get("Details") or {}).get("JobSummary") or "",
                    raw={"attribution": "USAJOBS", **item},
                )
            )
        return jobs


class JoobleSource:
    name = "jooble"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        keys = (prefs.get("keys") or {}).get("jooble") or {}
        if fixtures_enabled():
            payload = load_fixture("jooble")
        elif keys.get("api_key"):
            payload = post_json(
                f"https://jooble.org/api/{keys['api_key']}",
                {"keywords": " ".join(prefs.get("target_titles") or ["engineer"]), "location": "Remote"},
                hosts=PROVIDER_HOSTS["jooble"],
            )
        else:
            return []
        jobs = []
        for item in payload.get("jobs") or []:
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("id")),
                    company=item.get("company") or "",
                    title=item.get("title") or "",
                    location=item.get("location") or "",
                    remote="remote" in (item.get("location") or "").lower(),
                    url=item.get("link") or "",
                    apply_url=item.get("link") or "",
                    description=item.get("snippet") or "",
                    raw={"attribution": "Jooble", **item},
                )
            )
        return jobs


class CareerjetSource:
    name = "careerjet"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        keys = (prefs.get("keys") or {}).get("careerjet") or {}
        if fixtures_enabled():
            payload = load_fixture("careerjet")
        elif keys.get("affiliate_id"):
            query = urlencode(
                {
                    "affid": keys["affiliate_id"],
                    "keywords": " ".join(prefs.get("target_titles") or ["engineer"]),
                    "location": "Remote",
                    "user_ip": "1.1.1.1",
                    "user_agent": "RaptorScout",
                }
            )
            payload = get_json(
                f"https://public.api.careerjet.net/search?{query}",
                hosts=PROVIDER_HOSTS["careerjet"],
            )
        else:
            return []
        jobs = []
        for idx, item in enumerate(payload.get("jobs") or []):
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("url") or idx),
                    company=item.get("company") or "",
                    title=item.get("title") or "",
                    location=item.get("locations") or "",
                    remote="remote" in (item.get("locations") or "").lower(),
                    url=item.get("url") or "",
                    apply_url=item.get("url") or "",
                    description=item.get("description") or "",
                    raw={"attribution": "Careerjet", **item},
                )
            )
        return jobs


class SmartRecruitersSource:
    name = "smartrecruiters"

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]:
        jobs: list[DiscoveredJob] = []
        boards = prefs.get("smartrecruiters_boards") or []
        if fixtures_enabled() and not boards:
            payload = load_fixture("smartrecruiters")
            return self._parse(payload, "fixture")
        for board in boards:
            token = str(board).strip()
            if not token or "/" in token or ".." in token:
                continue
            if fixtures_enabled():
                payload = load_fixture("smartrecruiters")
            else:
                payload = get_json(
                    f"https://api.smartrecruiters.com/v1/companies/{token}/postings",
                    hosts=PROVIDER_HOSTS["smartrecruiters"],
                )
            jobs.extend(self._parse(payload, token))
        return jobs

    def _parse(self, payload: dict, company: str) -> list[DiscoveredJob]:
        jobs = []
        for item in payload.get("content") or []:
            loc = item.get("location") or {}
            location = loc.get("city") or ""
            desc = (((item.get("jobAd") or {}).get("sections") or {}).get("jobDescription") or {}).get("text") or ""
            jobs.append(
                _job(
                    source=self.name,
                    external_id=str(item.get("id")),
                    company=((item.get("company") or {}).get("name")) or company,
                    title=item.get("name") or "",
                    location=location,
                    remote=bool(loc.get("remote")) or "remote" in location.lower(),
                    url=item.get("ref") or "",
                    apply_url=item.get("ref") or "",
                    description=desc,
                    raw=item,
                )
            )
        return jobs
