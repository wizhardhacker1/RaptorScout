import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.db import get_db
from app.deps import client_ip, require_admin, require_csrf, require_staff, staff_role
from app.models import RecoveryCode, User, UserIntegration
from app.schemas import StaffRoleIn, TrialIn
from app.security import CLEARED_MFA_SECRET, hash_password
from app.services.storage import get_bytes
from app.services.system import system_status
from app.services.trials import trial_status
from fastapi import Response

router = APIRouter(prefix="/admin", tags=["admin"])


def _user_row(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": staff_role(user) if staff_role(user) != "user" else user.role,
        "disabled": user.disabled,
        "mfa_enabled": user.mfa_enabled,
        "onboarding_complete": user.onboarding_complete,
        "auto_apply_enabled": user.auto_apply_enabled,
        "has_avatar": bool(user.avatar_key),
        "trial": trial_status(user),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/system")
def admin_system(_user: User = Depends(require_admin)):
    return system_status()


@router.get("/ai-status")
def admin_ai_status(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    settings = get_settings()
    user_key = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user.id, UserIntegration.provider == "llm")
        .one_or_none()
    )
    configured = bool(settings.llm_api_key) or bool(user_key and user_key.config_encrypted)
    forced = settings.llm_force_mock or settings.testing
    return {
        "configured": configured and not forced,
        "banner": "" if configured and not forced else "AI not configured",
    }


@router.get("/users")
def list_users(
    q: str = Query(default="", max_length=200),
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    needle = q.strip().lower()
    if needle:
        like = f"%{needle}%"
        query = query.filter(or_(User.email.ilike(like), User.full_name.ilike(like)))
    rows = query.order_by(User.created_at.desc()).limit(100).all()
    return {"users": [_user_row(row) for row in rows], "staff_role": staff_role(staff)}


@router.get("/users/{user_id}")
def get_user(user_id: str, staff: User = Depends(require_staff), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"user": _user_row(user), "staff_role": staff_role(staff)}


@router.get("/users/{user_id}/avatar")
def staff_avatar(user_id: str, _staff: User = Depends(require_staff), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user or not user.avatar_key or not user.avatar_key.startswith(f"users/{user.id}/"):
        raise HTTPException(status_code=404, detail="No profile picture")
    return Response(
        content=get_bytes(user.avatar_key),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


def _target(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/users/{user_id}/disable")
def disable_user(
    user_id: str,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user = _target(db, user_id)
    if user.id == staff.id:
        raise HTTPException(status_code=400, detail="You cannot disable your own account")
    user.disabled = True
    audit(db, "staff_disable_user", user.email, user.id, client_ip(request), actor=staff.email)
    db.commit()
    return {"user": _user_row(user)}


@router.post("/users/{user_id}/enable")
def enable_user(
    user_id: str,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user = _target(db, user_id)
    user.disabled = False
    audit(db, "staff_enable_user", user.email, user.id, client_ip(request), actor=staff.email)
    db.commit()
    return {"user": _user_row(user)}


@router.post("/users/{user_id}/reset-password")
def staff_reset_password(
    user_id: str,
    request: Request,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user = _target(db, user_id)
    temp = secrets.token_urlsafe(18)
    user.password_hash = hash_password(temp)
    user.must_change_password = True
    user.failed_logins = 0
    user.locked_until = None
    audit(db, "staff_reset_password", user.email, user.id, client_ip(request), actor=staff.email)
    db.commit()
    return {"temporary_password": temp, "email": user.email}


@router.post("/users/{user_id}/reset-mfa")
def staff_reset_mfa(
    user_id: str,
    request: Request,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user = _target(db, user_id)
    user.mfa_enabled = False
    user.mfa_secret_encrypted = CLEARED_MFA_SECRET
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    audit(db, "staff_reset_mfa", user.email, user.id, client_ip(request), actor=staff.email)
    db.commit()
    return {"user": _user_row(user)}


@router.post("/users/{user_id}/trial")
def grant_trial(
    user_id: str,
    payload: TrialIn,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if payload.days is None and payload.applications is None:
        raise HTTPException(status_code=400, detail="Set trial days, applications, or both")
    user = _target(db, user_id)
    if payload.days is not None:
        user.trial_ends_at = datetime.now(timezone.utc) + timedelta(days=payload.days)
    if payload.applications is not None:
        user.trial_application_limit = payload.applications
        user.trial_applications_used = 0
    audit(
        db,
        "staff_grant_trial",
        f"{user.email} days={payload.days} applications={payload.applications}",
        user.id,
        client_ip(request),
        actor=staff.email,
    )
    db.commit()
    return {"user": _user_row(user)}


@router.post("/users/{user_id}/role")
def change_role(
    user_id: str,
    payload: StaffRoleIn,
    request: Request,
    staff: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user = _target(db, user_id)
    if user.id == staff.id and payload.role != "admin":
        raise HTTPException(status_code=400, detail="You cannot remove your own admin role")
    user.role = payload.role
    audit(db, "staff_change_role", f"{user.email} -> {payload.role}", user.id, client_ip(request), actor=staff.email)
    db.commit()
    return {"user": _user_row(user)}
