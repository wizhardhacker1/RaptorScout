from __future__ import annotations

import re
from urllib.parse import urlparse

from app.ssrf import hostname_allowed

INTERVIEW_PAT = re.compile(
    r"\b(interview|schedule a call|phone screen|onsite|availability|meet with)\b", re.I
)
REJECT_PAT = re.compile(
    r"\b(unfortunately|not moving forward|other candidates|rejected|no longer|will not be proceeding)\b",
    re.I,
)
OFFER_PAT = re.compile(r"\b(offer letter|pleased to offer|job offer|offer of employment)\b", re.I)
VIEWED_PAT = re.compile(r"\b(application (was )?viewed|reviewed your application|thanks for applying)\b", re.I)
VERIFY_PAT = re.compile(r"https?://[^\s\"'<>]+", re.I)


def classify_email(subject: str, body: str) -> str:
    text = f"{subject}\n{body}"
    if REJECT_PAT.search(text):
        return "rejection"
    if OFFER_PAT.search(text):
        return "offer"
    if INTERVIEW_PAT.search(text):
        return "interview"
    if VIEWED_PAT.search(text):
        return "viewed"
    if re.search(r"\b(verify|confirm your email|activate your account|complete your registration)\b", text, re.I):
        return "verification"
    return "other"


def extract_verification_links(body: str, allowlist: list[str]) -> list[str]:
    links = []
    for match in VERIFY_PAT.findall(body or ""):
        url = match.rstrip(").,]>\"'")
        host = (urlparse(url).hostname or "").lower()
        if hostname_allowed(url, allowlist) and host:
            links.append(url)
    return links
