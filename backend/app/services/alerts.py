from __future__ import annotations

import re
from urllib.parse import urlparse

from app.services.dedupe import canonical_url

ALERT_SENDERS = {
    "linkedin": re.compile(r"linkedin\.com", re.I),
    "indeed": re.compile(r"indeed\.com", re.I),
    "glassdoor": re.compile(r"glassdoor\.com", re.I),
    "ziprecruiter": re.compile(r"ziprecruiter\.com", re.I),
}

LINK_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
ATS_HOSTS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "smartrecruiters.com",
    "myworkdayjobs.com",
)


def detect_alert_source(sender: str, subject: str, body: str) -> str | None:
    hay = f"{sender}\n{subject}\n{body}"
    if not re.search(r"job alert|jobs? for you|new jobs", hay, re.I):
        return None
    for name, pat in ALERT_SENDERS.items():
        if pat.search(hay):
            return name
    return None


def _clean(url: str) -> str:
    return url.rstrip(").,]>\"'")


def parse_alert_email(sender: str, subject: str, body: str) -> list[dict]:
    source = detect_alert_source(sender, subject, body)
    if not source:
        return []
    jobs = []
    blocks = re.split(r"\n{2,}", body or "")
    for block in blocks:
        links = [_clean(u) for u in LINK_RE.findall(block)]
        if not links:
            continue
        title = ""
        company = ""
        location = ""
        for line in block.splitlines():
            line = line.strip()
            if line.lower().startswith("title:"):
                title = line.split(":", 1)[1].strip()
            elif line.lower().startswith("company:"):
                company = line.split(":", 1)[1].strip()
            elif line.lower().startswith("location:"):
                location = line.split(":", 1)[1].strip()
        if not title:
            title = subject.replace("Job alert:", "").strip() or "Untitled role"
        posting = links[0]
        ats = ""
        for link in links:
            host = (urlparse(link).hostname or "").lower()
            if any(host == h or host.endswith("." + h) for h in ATS_HOSTS):
                ats = link
                break
        jobs.append(
            {
                "source": source,
                "title": title,
                "company": company or "Unknown",
                "location": location,
                "url": posting,
                "apply_url": ats or posting,
                "ats_url": ats,
                "canonical": canonical_url(ats or posting),
            }
        )
    return jobs
