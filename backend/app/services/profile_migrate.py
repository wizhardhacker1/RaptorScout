"""Merge legacy onboarding, preferences, and resume data into the unified profile."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import JobPreference, Resume, User
from app.services.target_roles import normalize_roles, role_titles, roles_from_legacy

STALE_NOTES = ("summary was rejected", "AI not configured / AI error")


def migrate_user(user: User) -> bool:
    changed = False
    resume = user.resume
    prefs = user.preferences
    if resume and resume.ai_note and any(marker.lower() in resume.ai_note.lower() for marker in STALE_NOTES):
        resume.ai_note = ""
        changed = True
    if prefs:
        roles = roles_from_legacy(prefs)
        if roles and roles != (prefs.target_roles or []):
            prefs.target_roles = roles
            prefs.target_titles = role_titles(roles)
            changed = True
        if not prefs.min_pay and prefs.min_salary:
            prefs.min_pay = prefs.min_salary
            changed = True
        if prefs.work_settings:
            prefs.remote_only = prefs.work_settings == ["remote"]
        if resume and not prefs.location_label and resume.location:
            from app.services.geocode import normalize_location

            home = normalize_location(resume.location)
            if home.get("label"):
                prefs.location_label = home["label"]
                prefs.location_city = home["city"]
                prefs.location_state = home["state"]
                prefs.location_zip = home["zip"]
                prefs.location_lat = home["lat"]
                prefs.location_lon = home["lon"]
                prefs.locations = [home["label"]]
                changed = True
        if resume and prefs.location_label and not resume.location:
            resume.location = prefs.location_label
            provenance = dict(resume.field_provenance or {})
            provenance.setdefault("location", "user-entered")
            resume.field_provenance = provenance
            changed = True
    state = user.interview_state or {}
    profile = state.get("profile") or {}
    if prefs and profile and not (prefs.target_roles or []):
        fields = profile.get("fields") or ([profile.get("field")] if profile.get("field") else [])
        roles = normalize_roles([{"title": item, "source": "user-entered"} for item in fields if item])
        if roles:
            prefs.target_roles = roles
            prefs.target_titles = role_titles(roles)
            changed = True
    return changed


def migrate_profiles(db: Session) -> int:
    updated = 0
    for user in db.query(User).all():
        if user.resume is None:
            continue
        if user.preferences is None:
            db.add(JobPreference(user_id=user.id))
            db.flush()
            db.refresh(user)
        if migrate_user(user):
            updated += 1
    if updated:
        db.commit()
    return updated
