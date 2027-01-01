"""Per-board compliance, health, and decision logging."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from sqlalchemy.orm import Session

from app.audit import audit
from app.models import Application, BoardPolicy, JobPreference, SourceHealth, User
from app.services.health import record_source_run, sanitize_error
from app.services.review import is_manual_source
from app.sources.http import PROVIDER_HOSTS, fixtures_enabled
from app.ssrf import SSRFError, hostname_allowed, validate_public_url

BOARD_SOURCES = (
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "workday",
    "adzuna",
    "jooble",
    "careerjet",
    "usajobs",
    "muse",
    "remotive",
    "remoteok",
    "weworkremotely",
    "fixture",
)
FAIL_PAUSE_AFTER = 3
HEALTH_URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/greenhouse/jobs",
    "lever": "https://api.lever.co/v0/postings/lever",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/ashby",
    "adzuna": "https://api.adzuna.com/v1/api/jobs/gb/search/1",
    "jooble": "https://jooble.org/api/",
    "careerjet": "https://public.api.careerjet.net/search",
    "usajobs": "https://data.usajobs.gov/api/search",
    "muse": "https://www.themuse.com/api/public/jobs",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/smartrecruiters/postings",
    "remotive": "https://remotive.com/api/remote-jobs",
    "remoteok": "https://remoteok.com/api",
    "weworkremotely": "https://weworkremotely.com/remote-jobs.rss",
}


def policy_for(db: Session, source: str) -> BoardPolicy:
    row = db.get(BoardPolicy, source)
    if row:
        return row
    row = BoardPolicy(source=source, updated_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    return row


def policy_view(row: BoardPolicy) -> dict:
    return {
        "source": row.source,
        "disabled": bool(row.disabled),
        "max_per_hour": row.max_per_hour,
        "max_per_day": row.max_per_day,
        "respect_robots": bool(row.respect_robots),
        "respect_terms": bool(row.respect_terms),
    }


def _submitted_since(db: Session, user_id: str, source: str, since: datetime) -> int:
    return (
        db.query(Application)
        .join(Application.job)
        .filter(
            Application.user_id == user_id,
            Application.submitted_at.isnot(None),
            Application.submitted_at >= since,
        )
        .filter((Application.job.has(ats_type=source)) | (Application.job.has(source=source)))
        .count()
    )


def robots_allows(url: str) -> bool:
    if fixtures_enabled():
        return True
    parsed = urlparse(url or "")
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        return False
    robots_url = f"{parsed.scheme}://{parsed.hostname}/robots.txt"
    try:
        validate_public_url(robots_url)
        import httpx

        with httpx.Client(timeout=8.0, follow_redirects=False) as client:
            response = client.get(robots_url)
        if response.status_code >= 400:
            return False
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return bool(parser.can_fetch("SierraX-RaptorScout", url))
    except (SSRFError, Exception):
        return False


def board_block_reason(db: Session, user: User, job: dict, *, applying: bool) -> str:
    source = str(job.get("source") or "")
    company = str(job.get("company") or "")
    prefs = user.preferences
    policy = policy_for(db, source) if source else None
    if policy and policy.disabled:
        return f"Board {source} is disabled by an administrator."
    opted = [item.lower() for item in ((prefs.board_opt_out if prefs else None) or [])]
    if source.lower() in opted:
        return f"Board {source} is on the do-not-apply list."
    blocked = [item.lower() for item in ((prefs.company_blacklist if prefs else None) or [])]
    if company.lower() in blocked:
        return f"Company '{company}' is on the do-not-apply list."
    if applying and policy:
        now = datetime.now(timezone.utc)
        if _submitted_since(db, user.id, source, now - timedelta(hours=1)) >= policy.max_per_hour:
            return f"Board {source} reached the hourly apply limit."
        if _submitted_since(db, user.id, source, now - timedelta(days=1)) >= policy.max_per_day:
            return f"Board {source} reached the daily apply limit."
        target = str(job.get("apply_url") or job.get("url") or "")
        if policy.respect_terms and is_manual_source(job):
            return "Board terms require a manual application."
        apply_hosts = {
            "greenhouse": ["greenhouse.io"],
            "lever": ["lever.co"],
            "ashby": ["ashbyhq.com"],
            "workday": ["myworkdayjobs.com", "workday.com"],
        }
        hosts = apply_hosts.get(source) or PROVIDER_HOSTS.get(source) or []
        if policy.respect_terms and hosts and target and not hostname_allowed(target, hosts):
            return "Apply URL is outside this board's allowed hosts."
        if policy.respect_robots and target and not robots_allows(target):
            return "robots.txt disallows this application URL."
    return ""


def log_board_decision(db: Session, user: User, source: str, decision: str, reason: str, application_id: str = "") -> None:
    audit(
        db,
        "board_decision",
        f"{source}: {decision}: {reason}"[:500],
        user.id,
        purpose="board_compliance",
        application_id=application_id,
        actor="worker",
    )


def check_board_health(db: Session, source: str) -> dict:
    """Probe one board. Tests and CI stay on the mock path and do not call job sites."""
    policy = policy_for(db, source)
    error = ""
    login_ok = True
    selector_ok = True
    mode = "mock" if fixtures_enabled() else "live"
    if not fixtures_enabled():
        url = HEALTH_URLS.get(source)
        if not url:
            error = "No health URL for this board"
        else:
            try:
                validate_public_url(url)
                import httpx

                with httpx.Client(timeout=10.0, follow_redirects=False) as client:
                    response = client.get(url)
                if response.status_code in {401, 403}:
                    login_ok = False
                    error = f"Board login or key check failed ({response.status_code})"
                elif response.status_code >= 500:
                    error = f"Board returned HTTP {response.status_code}"
                elif response.status_code >= 400 and source in {"greenhouse", "lever", "ashby"}:
                    selector_ok = False
                    error = f"Board listing was not reachable ({response.status_code})"
            except Exception as exc:  # noqa: BLE001
                error = sanitize_error(str(exc))
    row = record_source_run(
        db,
        user_id=None,
        source=source,
        mode=mode,
        jobs_found=0,
        error=error,
    )
    row.login_ok = login_ok
    row.selector_ok = selector_ok
    if row.consecutive_failures >= FAIL_PAUSE_AFTER and not policy.disabled:
        policy.disabled = True
        audit(db, "board_auto_pause", f"{source} after {row.consecutive_failures} failures", None, purpose="board_health", actor="worker")
    db.flush()
    return {
        "source": source,
        "mode": mode,
        "ok": not error,
        "last_error": row.last_error,
        "consecutive_failures": row.consecutive_failures,
        "login_ok": row.login_ok,
        "selector_ok": row.selector_ok,
        "disabled": policy.disabled,
        "last_run_at": row.last_run_at.isoformat() if row.last_run_at else None,
    }


def check_all_boards(db: Session) -> list[dict]:
    return [check_board_health(db, source) for source in BOARD_SOURCES if source != "fixture" or fixtures_enabled()]
