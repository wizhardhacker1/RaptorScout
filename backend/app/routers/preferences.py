from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf, require_mfa
from app.models import Application, JobPreference, User
from app.schemas import PreferencesIn, ProfileIn
from app.services.review import decide_route

router = APIRouter(tags=["preferences"])


def _prefs(p: JobPreference, user: User) -> dict:
    return {
        "target_titles": p.target_titles or [],
        "remote_only": p.remote_only,
        "locations": p.locations or [],
        "min_salary": p.min_salary,
        "company_blacklist": p.company_blacklist or [],
        "board_opt_out": p.board_opt_out or [],
        "match_threshold": p.match_threshold,
        "daily_apply_cap": p.daily_apply_cap,
        "greenhouse_boards": p.greenhouse_boards or [],
        "lever_companies": p.lever_companies or [],
        "ashby_boards": p.ashby_boards or [],
        "auto_apply": p.auto_apply,
        "review_queue_enabled": user.review_queue_enabled,
        "review_mode": user.review_mode,
        "auto_submit_threshold": user.auto_submit_threshold,
        "review_floor": user.review_floor,
        "min_pay": p.min_pay,
        "pay_period": p.pay_period,
        "schedule": p.schedule,
        "job_types": p.job_types or [],
        "career_profiles": p.career_profiles or [],
        "location_label": p.location_label or "",
        "location_city": p.location_city or "",
        "location_state": p.location_state or "",
        "location_zip": p.location_zip or "",
        "work_settings": p.work_settings or [],
        "willing_to_relocate": bool(p.willing_to_relocate),
        "relocate_to": p.relocate_to or "",
        "timezone": p.timezone or "",
        "radius_miles": p.radius_miles,
        "notify_prefs": user.notify_prefs or {},
        "quiet_hours_start": user.quiet_hours_start,
        "quiet_hours_end": user.quiet_hours_end,
        "alert_batch_minutes": user.alert_batch_minutes,
        "audit_retention_days": user.audit_retention_days,
        "under_18": user.under_18,
    }


@router.post("/preferences/normalize-location")
def normalize_preference_location(payload: dict, user: User = Depends(get_current_user)):
    from app.services.geocode import normalize_location

    return normalize_location(str(payload.get("query") or ""))


@router.get("/preferences")
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prefs = db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    if not prefs:
        raise HTTPException(status_code=404, detail="Preferences not found")
    return _prefs(prefs, user)


@router.put("/preferences")
def put_preferences(
    payload: PreferencesIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    prefs = db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    if not prefs:
        prefs = JobPreference(user_id=user.id)
        db.add(prefs)
    from app.services.target_roles import normalize_roles, role_titles

    roles = normalize_roles(payload.target_titles or payload.career_profiles)
    prefs.target_roles = roles
    prefs.target_titles = role_titles(roles) or payload.target_titles
    prefs.remote_only = payload.remote_only
    prefs.locations = payload.locations
    prefs.min_salary = payload.min_salary
    prefs.company_blacklist = payload.company_blacklist
    prefs.board_opt_out = [item.strip().lower() for item in payload.board_opt_out if item.strip()]
    prefs.match_threshold = payload.match_threshold
    prefs.daily_apply_cap = payload.daily_apply_cap
    prefs.greenhouse_boards = payload.greenhouse_boards
    prefs.lever_companies = payload.lever_companies
    prefs.ashby_boards = payload.ashby_boards
    if payload.auto_apply and not user.mfa_enabled:
        raise HTTPException(status_code=403, detail="MFA required before enabling auto-apply")
    prefs.auto_apply = payload.auto_apply
    user.auto_apply_enabled = payload.auto_apply
    user.review_queue_enabled = payload.review_mode == "always" or payload.review_queue_enabled
    user.review_mode = payload.review_mode if payload.review_mode in {"auto", "always", "never"} else "auto"
    user.auto_submit_threshold = payload.auto_submit_threshold
    user.review_floor = payload.review_floor
    prefs.min_pay = payload.min_pay
    prefs.pay_period = payload.pay_period if payload.pay_period in {"salary", "hourly"} else "salary"
    prefs.schedule = payload.schedule
    prefs.job_types = payload.job_types
    prefs.career_profiles = []
    if payload.career_profiles:
        merged = normalize_roles([*(prefs.target_roles or []), *payload.career_profiles])
        prefs.target_roles = merged
        prefs.target_titles = role_titles(merged)
    prefs.radius_miles = payload.radius_miles
    prefs.work_settings = [item for item in payload.work_settings if item]
    prefs.willing_to_relocate = payload.willing_to_relocate
    from app.services.geocode import normalize_location

    if payload.location_query:
        home = normalize_location(payload.location_query)
        prefs.location_label = home["label"]
        prefs.location_city = home["city"]
        prefs.location_state = home["state"]
        prefs.location_zip = home["zip"]
        prefs.location_lat = home["lat"]
        prefs.location_lon = home["lon"]
        if home["label"]:
            prefs.locations = [home["label"]]
        if not payload.timezone and home["timezone"]:
            prefs.timezone = home["timezone"]
    if payload.timezone:
        prefs.timezone = payload.timezone
    relocated = normalize_location(payload.relocate_to)
    prefs.relocate_to = relocated["label"] if payload.willing_to_relocate else ""
    if payload.work_settings:
        prefs.remote_only = payload.work_settings == ["remote"]
    from app.services.candidate_graph import refresh_candidate

    refresh_candidate(db, user, None, reparse=False)
    db.commit()
    return _prefs(prefs, user)


def _route_counts(apps: list[Application], mode: str, threshold: int, floor: int) -> dict:
    counts = {"auto_submit": 0, "review": 0, "skip": 0, "reasons": {}}
    for app in apps:
        route, reason = decide_route(
            mode=mode,
            score=app.match_score or 0,
            threshold=threshold,
            review_floor=floor,
            failures=[],
            manual=False,
        )
        key = "auto_submit" if route == "auto" else "review" if route == "review" else "skip"
        counts[key] += 1
        counts["reasons"][reason] = counts["reasons"].get(reason, 0) + 1
    return counts


@router.get("/preferences/automation")
def automation_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=7)
    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id, Application.created_at >= since)
        .all()
    )
    submitted = sum(1 for app in apps if app.status in {"applied", "viewed", "interview", "offer", "hired"} and app.submitted_at)
    review = sum(1 for app in apps if app.status == "action_required")
    skipped = sum(1 for app in apps if app.status in {"rejected", "queued"} and (app.skip_reason or app.action_reason))
    reasons: dict[str, int] = {}
    for app in apps:
        reason = app.skip_reason or app.action_reason
        if reason and app.status in {"rejected", "queued", "action_required"}:
            reasons[reason] = reasons.get(reason, 0) + 1
    return {
        "window_days": 7,
        "auto_submitted": submitted,
        "sent_to_review": review,
        "skipped": skipped,
        "reasons": reasons,
        "review_mode": user.review_mode or "auto",
        "auto_submit_threshold": user.auto_submit_threshold or 85,
        "review_floor": user.review_floor or 70,
        "rules": {
            "below_floor": f"Scores below {user.review_floor or 70} are skipped.",
            "review_band": f"Scores from {user.review_floor or 70} to {(user.auto_submit_threshold or 85) - 1} need approval.",
            "auto_band": f"Scores at or above {user.auto_submit_threshold or 85} auto-submit when checks pass.",
        },
    }


@router.post("/preferences/dry-run")
def dry_run_rules(
    payload: PreferencesIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    apps = db.query(Application).filter(Application.user_id == user.id).all()
    mode = payload.review_mode if payload.review_mode in {"auto", "always", "never"} else "auto"
    preview = _route_counts(apps, mode, payload.auto_submit_threshold, payload.review_floor)
    return {
        "saved": False,
        "applications": len(apps),
        "would_auto_submit": preview["auto_submit"],
        "would_review": preview["review"],
        "would_skip": preview["skip"],
        "reasons": preview["reasons"],
        "review_mode": mode,
        "auto_submit_threshold": payload.auto_submit_threshold,
        "review_floor": payload.review_floor,
    }


@router.put("/profile")
def put_profile(
    payload: ProfileIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user.full_name = payload.full_name
    user.phone = payload.phone
    user.notify_email = payload.notify_email
    user.notify_sms = payload.notify_sms
    user.notify_prefs = payload.notify_prefs or user.notify_prefs or {}
    user.quiet_hours_start = payload.quiet_hours_start
    user.quiet_hours_end = payload.quiet_hours_end
    user.alert_batch_minutes = payload.alert_batch_minutes
    user.audit_retention_days = payload.audit_retention_days
    db.commit()
    return {"ok": True}


@router.post("/onboarding/complete")
def complete_onboarding(
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    from app.services.billing import get_settings_row, user_accepted

    settings = get_settings_row(db)
    if settings.enabled and not user_accepted(user, settings):
        raise HTTPException(status_code=400, detail="Accept the billing terms before finishing onboarding")
    user.onboarding_complete = True
    db.commit()
    return {"onboarding_complete": True}
