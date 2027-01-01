"""Unified applicant profile hub."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf, require_mfa
from app.models import JobPreference, Resume, User
from app.sanitize import sanitize_text
from app.services.geocode import normalize_location
from app.services.profile_migrate import migrate_user
from app.services.target_roles import normalize_roles, role_titles, suggest_roles

router = APIRouter(tags=["profile"])


class TargetRoleIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    keywords: list[str] = []
    seniority: str = ""
    source: str = "user-entered"
    reason: str = ""


class HubIn(BaseModel):
    target_roles: list[TargetRoleIn] | None = None
    location_query: str | None = None
    work_settings: list[str] | None = None
    radius_miles: int | None = None
    willing_to_relocate: bool | None = None
    relocate_to: str | None = None
    timezone: str | None = None
    min_pay: int | None = None
    pay_period: str | None = None
    job_types: list[str] | None = None
    schedule: str | None = None
    match_threshold: int | None = None
    daily_apply_cap: int | None = None
    auto_apply: bool | None = None
    review_mode: str | None = None
    company_blacklist: list[str] | None = None


def _completeness(resume: Resume, prefs: JobPreference) -> dict:
    checks = {
        "resume": bool(resume.experience or resume.summary_html),
        "target_roles": bool(prefs.target_roles or prefs.target_titles),
        "location": bool(prefs.location_label or resume.location),
        "assessment": bool((resume.behavioral_profile or {}).get("strengths") or resume.behavioral_qa),
        "search": bool(prefs.work_settings or prefs.job_types),
    }
    done = sum(1 for value in checks.values() if value)
    return {"percent": int(round(100 * done / len(checks))), "sections": checks}


def _hub(user: User, resume: Resume, prefs: JobPreference) -> dict:
    roles = normalize_roles(prefs.target_roles or []) or normalize_roles(prefs.target_titles or [])
    return {
        "completeness": _completeness(resume, prefs),
        "resume": {
            "headline": resume.headline,
            "summary_html": resume.summary_html,
            "location": resume.location,
            "skills": resume.skills or [],
            "suggested_skills": resume.suggested_skills or [],
            "experience": resume.experience or [],
            "ai_note": resume.ai_note or "",
            "field_provenance": resume.field_provenance or {},
            "profile_suggestions": resume.profile_suggestions or {},
        },
        "target_roles": roles,
        "location": {
            "label": prefs.location_label or resume.location or "",
            "city": prefs.location_city or "",
            "state": prefs.location_state or "",
            "zip": prefs.location_zip or "",
            "work_settings": prefs.work_settings or [],
            "radius_miles": prefs.radius_miles,
            "willing_to_relocate": bool(prefs.willing_to_relocate),
            "relocate_to": prefs.relocate_to or "",
            "timezone": prefs.timezone or "",
        },
        "assessment": resume.behavioral_profile or {},
        "search": {
            "min_pay": prefs.min_pay or prefs.min_salary or 0,
            "pay_period": prefs.pay_period or "salary",
            "job_types": prefs.job_types or [],
            "schedule": prefs.schedule or "",
            "match_threshold": prefs.match_threshold,
            "daily_apply_cap": prefs.daily_apply_cap,
            "auto_apply": bool(prefs.auto_apply),
            "review_mode": user.review_mode or "auto",
            "company_blacklist": prefs.company_blacklist or [],
        },
    }


def _records(db: Session, user: User) -> tuple[Resume, JobPreference]:
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    prefs = db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    if not resume or not prefs:
        raise HTTPException(status_code=404, detail="Profile not found")
    migrate_user(user)
    return resume, prefs


@router.get("/profile/hub")
def get_hub(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume, prefs = _records(db, user)
    db.commit()
    return _hub(user, resume, prefs)


@router.get("/profile/role-suggestions")
def role_suggestions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.llm.provider import provider_for_user
    from app.services.tailor import resume_to_dict

    resume, _prefs = _records(db, user)
    return suggest_roles(resume_to_dict(resume, user), provider_for_user(db, user.id))


@router.get("/profile/role-search")
def role_search(q: str = "", user: User = Depends(get_current_user)):
    from app.services.taxonomy import search_occupations

    extras = [
        "Cisco network engineer",
        "AI architect",
        "IT manager",
        "Security analyst",
        "Help desk technician",
        "Software engineer",
    ]
    query = (q or "").strip().lower()
    hits = [{"title": title} for title in extras if not query or query in title.lower()]
    hits.extend({"title": row["title"]} for row in search_occupations(q, limit=8))
    seen = set()
    results = []
    for item in hits:
        key = item["title"].lower()
        if key in seen:
            continue
        seen.add(key)
        results.append(item)
    return {"results": results[:12]}


@router.put("/profile/hub")
def put_hub(
    payload: HubIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    resume, prefs = _records(db, user)
    provenance = dict(prefs.field_provenance or {})
    if payload.target_roles is not None:
        roles = normalize_roles([{**item.model_dump(), "source": "user-entered"} for item in payload.target_roles])
        prefs.target_roles = roles
        prefs.target_titles = role_titles(roles)
        prefs.career_profiles = []
        provenance["target_roles"] = "user-entered"
    if payload.location_query:
        home = normalize_location(payload.location_query)
        prefs.location_label = home["label"]
        prefs.location_city = home["city"]
        prefs.location_state = home["state"]
        prefs.location_zip = home["zip"]
        prefs.location_lat = home["lat"]
        prefs.location_lon = home["lon"]
        prefs.locations = [home["label"]] if home["label"] else []
        if home["label"] and not resume.location:
            resume.location = home["label"]
        if home.get("timezone") and not payload.timezone and not prefs.timezone:
            prefs.timezone = home["timezone"]
        provenance["location"] = "user-entered"
    if payload.work_settings is not None:
        prefs.work_settings = [sanitize_text(item, 20) for item in payload.work_settings if item]
        prefs.remote_only = prefs.work_settings == ["remote"]
        provenance["work_settings"] = "user-entered"
    if payload.radius_miles is not None:
        prefs.radius_miles = payload.radius_miles
    if payload.willing_to_relocate is not None:
        prefs.willing_to_relocate = payload.willing_to_relocate
    if payload.relocate_to is not None:
        prefs.relocate_to = normalize_location(payload.relocate_to).get("label") or ""
    if payload.timezone is not None:
        prefs.timezone = sanitize_text(payload.timezone, 80)
    if payload.min_pay is not None:
        prefs.min_pay = payload.min_pay
        prefs.min_salary = payload.min_pay
        provenance["min_pay"] = "user-entered"
    if payload.pay_period is not None:
        prefs.pay_period = payload.pay_period if payload.pay_period in {"salary", "hourly"} else "salary"
    if payload.job_types is not None:
        prefs.job_types = payload.job_types
    if payload.schedule is not None:
        prefs.schedule = sanitize_text(payload.schedule, 80)
    if payload.match_threshold is not None:
        prefs.match_threshold = payload.match_threshold
    if payload.daily_apply_cap is not None:
        prefs.daily_apply_cap = payload.daily_apply_cap
    if payload.company_blacklist is not None:
        prefs.company_blacklist = payload.company_blacklist
    if payload.review_mode in {"auto", "always", "never"}:
        user.review_mode = payload.review_mode
    if payload.auto_apply is not None:
        if payload.auto_apply and not user.mfa_enabled:
            raise HTTPException(status_code=403, detail="MFA required before enabling auto-apply")
        prefs.auto_apply = payload.auto_apply
        user.auto_apply_enabled = payload.auto_apply
    prefs.field_provenance = provenance
    from app.services.candidate_graph import refresh_candidate

    refresh_candidate(db, user, None, reparse=False)
    db.commit()
    return _hub(user, resume, prefs)
