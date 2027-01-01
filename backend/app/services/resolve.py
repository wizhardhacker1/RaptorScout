"""Resolve aggregator listings to a public employer ATS apply URL.

Tests and CI read recorded fixtures only. Live resolution follows allowlisted
redirects and never logs into LinkedIn, Indeed, Monster, or other aggregators.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.sources.http import _rate_limit, fixtures_enabled
from app.ssrf import hostname_allowed, validate_public_url

AGGREGATORS = {
    "linkedin",
    "indeed",
    "monster",
    "glassdoor",
    "ziprecruiter",
    "adzuna",
    "jooble",
    "careerjet",
    "muse",
    "remotive",
    "remoteok",
    "weworkremotely",
    "usajobs",
    "bookmark",
}
PUBLIC_REMOTE = {"remoteok", "weworkremotely"}
ATS_HOSTS = {
    "greenhouse": ("greenhouse.io",),
    "lever": ("lever.co",),
    "ashby": ("ashbyhq.com",),
    "workday": ("myworkdayjobs.com", "workday.com"),
}
REDIRECT_HOSTS = (
    "linkedin.com",
    "indeed.com",
    "monster.com",
    "glassdoor.com",
    "ziprecruiter.com",
    "adzuna.com",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "myworkdayjobs.com",
    "workday.com",
)
LINK_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
FORM_FIELDS = {
    "greenhouse": {"full_name": "name", "email": "email", "phone": "phone", "resume": "resume"},
    "lever": {"full_name": "name", "email": "email", "phone": "phone", "resume": "resume"},
    "ashby": {"full_name": "_systemfield_name", "email": "_systemfield_email", "phone": "_systemfield_phone", "resume": "_systemfield_resume"},
    "workday": {"full_name": "legalName", "email": "email", "phone": "phone", "resume": "resume"},
}


def ats_type_for(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    for name, hosts in ATS_HOSTS.items():
        if any(host == item or host.endswith("." + item) for item in hosts):
            return name
    return ""


def form_fields_for(ats_type: str) -> dict[str, str]:
    return dict(FORM_FIELDS.get(ats_type) or {})


SOURCE_LABELS = {
    "remoteok": "Remote OK",
    "weworkremotely": "We Work Remotely",
    "adzuna": "Adzuna",
    "jooble": "Jooble",
    "careerjet": "Careerjet",
    "muse": "The Muse",
    "remotive": "Remotive",
    "usajobs": "USAJOBS",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "smartrecruiters": "SmartRecruiters",
    "fixture": "Fixture",
    "linkedin": "LinkedIn",
    "indeed": "Indeed",
}


def source_label(source: str) -> str:
    name = SOURCE_LABELS.get((source or "").lower()) or (source or "Unknown")
    return f"via {name}"


def apply_label(ats_type: str) -> str:
    names = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "workday": "Workday"}
    if ats_type in names:
        return f"Applying via {names[ats_type]} (employer site)"
    return ""


def _catalog() -> list[dict[str, Any]]:
    candidates = [
        Path(__file__).resolve().parents[3] / "fixtures" / "resolution" / "catalog.json",
        Path("/fixtures/resolution/catalog.json"),
    ]
    for path in candidates:
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            return list(payload.get("jobs") or [])
    return []


def _catalog_match(job: dict[str, Any]) -> dict[str, Any] | None:
    source = str(job.get("source") or "").lower()
    external_id = str(job.get("external_id") or "")
    company = str(job.get("company") or "").strip().lower()
    title = str(job.get("title") or "").strip().lower()
    for row in _catalog():
        if external_id and row.get("external_id") == external_id and (not row.get("source") or row.get("source") == source):
            return row
        if company and title and str(row.get("company") or "").strip().lower() == company and str(row.get("title") or "").strip().lower() == title:
            return row
    return None


def _links_in(job: dict[str, Any]) -> list[str]:
    blobs = [str(job.get("url") or ""), str(job.get("apply_url") or ""), str(job.get("description") or "")]
    raw = job.get("raw") or {}
    if isinstance(raw, dict):
        blobs.append(json.dumps(raw))
    found: list[str] = []
    for blob in blobs:
        found.extend(LINK_RE.findall(blob))
    return found


def _follow_recorded_or_live(url: str) -> str:
    if not url or fixtures_enabled():
        return url
    current = url
    for _ in range(3):
        host = (urlparse(current).hostname or "").lower()
        if not any(host == item or host.endswith("." + item) for item in REDIRECT_HOSTS):
            return current
        try:
            validate_public_url(current)
        except Exception:
            return ""
        if ats_type_for(current):
            return current
        _rate_limit(current)
        try:
            import httpx

            with httpx.Client(timeout=10.0, follow_redirects=False) as client:
                response = client.get(current, headers={"User-Agent": "RaptorScout/1.0"})
        except Exception:
            return current
        location = response.headers.get("location") or ""
        if response.status_code not in {301, 302, 303, 307, 308} or not location:
            return current
        current = location
    return current


def resolve_job(job: dict[str, Any]) -> dict[str, Any]:
    source = str(job.get("source") or "").lower()
    direct = ats_type_for(str(job.get("apply_url") or "")) or ats_type_for(str(job.get("url") or ""))
    if source in ATS_HOSTS and not direct:
        direct = source
    resolved = ""
    guest = source in {"greenhouse", "lever", "ashby"} or direct in {"greenhouse", "lever", "ashby"}
    if direct:
        resolved = str(job.get("apply_url") or job.get("url") or "")
        if not ats_type_for(resolved):
            resolved = str(job.get("url") or resolved)
    if not direct:
        for link in _links_in(job):
            kind = ats_type_for(link)
            if kind:
                direct = kind
                resolved = link.rstrip(").,]>\"'")
                guest = kind != "workday"
                break
    catalog = _catalog_match(job)
    if catalog:
        if catalog.get("needs_login"):
            return {
                "ats_type": "",
                "resolved_apply_url": "",
                "needs_login": True,
                "guest_apply": False,
                "apply_label": "",
            }
        direct = str(catalog.get("ats_type") or direct)
        resolved = str(catalog.get("resolved_apply_url") or resolved)
        guest = bool(catalog.get("guest_apply", direct in {"greenhouse", "lever", "ashby"}))
    if not direct and source in AGGREGATORS:
        followed = _follow_recorded_or_live(str(job.get("apply_url") or job.get("url") or ""))
        kind = ats_type_for(followed)
        if kind:
            direct = kind
            resolved = followed
            guest = kind != "workday"
    if direct == "workday" and not guest:
        return {
            "ats_type": "workday",
            "resolved_apply_url": resolved,
            "needs_login": True,
            "guest_apply": False,
            "apply_label": "",
        }
    if direct and resolved:
        return {
            "ats_type": direct,
            "resolved_apply_url": resolved,
            "needs_login": False,
            "guest_apply": guest or direct in {"greenhouse", "lever", "ashby"},
            "apply_label": apply_label(direct),
        }
    needs_login = source in AGGREGATORS and source not in PUBLIC_REMOTE
    return {
        "ats_type": "",
        "resolved_apply_url": "",
        "needs_login": needs_login,
        "guest_apply": False,
        "apply_label": "",
    }


def store_resolution(job: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = payload or {
        "source": job.source,
        "external_id": job.external_id,
        "company": job.company,
        "title": job.title,
        "url": job.url,
        "apply_url": job.apply_url,
        "description": job.description,
        "raw": job.raw or {},
    }
    resolved = resolve_job(data)
    job.ats_type = resolved["ats_type"]
    job.resolved_apply_url = resolved["resolved_apply_url"]
    job.needs_login = bool(resolved["needs_login"])
    job.guest_apply = bool(resolved["guest_apply"])
    if resolved["resolved_apply_url"]:
        job.apply_url = resolved["resolved_apply_url"]
    return resolved
