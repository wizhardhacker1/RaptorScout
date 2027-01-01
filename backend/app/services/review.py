from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urlparse

MANUAL_HOSTS = ("linkedin.com", "indeed.com", "monster.com", "glassdoor.com", "ziprecruiter.com")


def pdf_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_manual_source(job: dict[str, Any]) -> bool:
    if job.get("ats_type") in {"greenhouse", "lever", "ashby", "workday"} and (job.get("resolved_apply_url") or job.get("apply_url")):
        if job.get("ats_type") == "workday" and not job.get("guest_apply"):
            return True
        return False
    if job.get("needs_login"):
        return True
    source = (job.get("source") or "").lower()
    if source in {"linkedin", "indeed", "monster", "glassdoor", "ziprecruiter", "bookmark"}:
        return True
    for field in ("url", "apply_url"):
        host = (urlparse(job.get(field) or "").hostname or "").lower()
        if any(host == h or host.endswith("." + h) for h in MANUAL_HOSTS):
            return True
    return False


def quality_checks(master: dict[str, Any], tailored: dict[str, Any], job: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if not (tailored.get("headline") or master.get("headline")):
        failures.append("missing required field: headline")
    if not (tailored.get("summary_html") or "").strip():
        failures.append("LLM output failed validation: empty summary")
    if not (tailored.get("skills") or []):
        failures.append("missing required field: skills")
    master_companies = {(e.get("company") or "").strip().lower() for e in (master.get("experience") or [])}
    master_dates = {(e.get("dates") or "").strip().lower() for e in (master.get("experience") or [])}
    for exp in tailored.get("experience") or []:
        company = (exp.get("company") or "").strip().lower()
        dates = (exp.get("dates") or "").strip().lower()
        if company and master_companies and company not in master_companies:
            failures.append(f"hallucinated employer: {exp.get('company')}")
        if dates and master_dates and dates not in master_dates:
            failures.append(f"hallucinated date: {exp.get('dates')}")
    bank = {(qa.get("q") or "").strip().lower() for qa in (master.get("behavioral_qa") or []) if (qa.get("a") or "").strip()}
    required = job.get("required_questions") or []
    for question in required:
        if (question or "").strip().lower() not in bank:
            failures.append(f"unanswered required question: {question}")
    portal_q = job.get("portal_question") or ""
    if portal_q and portal_q.strip().lower() not in bank:
        failures.append(f"portal question not in Q&A bank: {portal_q}")
    if re.search(r"\b(lorem ipsum|todo|placeholder)\b", tailored.get("summary_html") or "", re.I):
        failures.append("LLM output failed validation: placeholder text")
    return failures


def decide_route(
    *,
    mode: str,
    score: int,
    threshold: int,
    review_floor: int,
    failures: list[str],
    manual: bool,
) -> tuple[str, str]:
    """Return (route, reason). route is auto, review, or hold."""
    if mode == "never":
        return "hold", "never auto-submit"
    if mode == "always" or manual or failures:
        reason = "review everything" if mode == "always" else (failures[0] if failures else "manual source")
        return "review", reason
    if score >= threshold:
        return "auto", f"auto: score {score} >= threshold, checks passed"
    if score >= review_floor:
        return "review", f"score {score} is below threshold {threshold} and above review floor {review_floor}"
    return "hold", f"score {score} is below review floor {review_floor}"
