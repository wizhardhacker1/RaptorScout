from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import JobPreference, User
from app.schemas import PreferencesIn, ProfileIn

router = APIRouter(tags=["preferences"])


def _prefs(p: JobPreference, user: User) -> dict:
    return {
        "target_titles": p.target_titles or [],
        "remote_only": p.remote_only,
        "locations": p.locations or [],
        "min_salary": p.min_salary,
        "company_blacklist": p.company_blacklist or [],
        "match_threshold": p.match_threshold,
        "daily_apply_cap": p.daily_apply_cap,
        "greenhouse_boards": p.greenhouse_boards or [],
        "lever_companies": p.lever_companies or [],
        "ashby_boards": p.ashby_boards or [],
        "auto_apply": p.auto_apply,
        "review_queue_enabled": user.review_queue_enabled,
    }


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
    prefs.target_titles = payload.target_titles
    prefs.remote_only = payload.remote_only
    prefs.locations = payload.locations
    prefs.min_salary = payload.min_salary
    prefs.company_blacklist = payload.company_blacklist
    prefs.match_threshold = payload.match_threshold
    prefs.daily_apply_cap = payload.daily_apply_cap
    prefs.greenhouse_boards = payload.greenhouse_boards
    prefs.lever_companies = payload.lever_companies
    prefs.ashby_boards = payload.ashby_boards
    if payload.auto_apply and not user.mfa_enabled:
        raise HTTPException(status_code=403, detail="MFA required before enabling auto-apply")
    prefs.auto_apply = payload.auto_apply
    user.auto_apply_enabled = payload.auto_apply
    user.review_queue_enabled = payload.review_queue_enabled
    db.commit()
    return _prefs(prefs, user)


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
    db.commit()
    return {"ok": True}


@router.post("/onboarding/complete")
def complete_onboarding(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user.onboarding_complete = True
    db.commit()
    return {"onboarding_complete": True}
