from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Cookie, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.security import csrf_ok, decode_token


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "")[:64]


def get_current_user(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    rs_session: str | None = Cookie(default=None, alias="rs_session"),
) -> User:
    from app.models import AuthSession
    from app.services.sessions import rotate_refresh, session_alive, touch_session

    settings = get_settings()
    token = rs_session or request.cookies.get(settings.session_cookie_name)
    payload = None
    if token:
        try:
            payload = decode_token(token)
        except Exception:
            payload = None
    row = None
    if payload and payload.get("typ") == "session" and payload.get("sid"):
        row = db.get(AuthSession, payload.get("sid"))
        if row and row.user_id == payload.get("sub") and session_alive(row):
            access = touch_session(db, row)
            _set_session_cookie(response, settings.session_cookie_name, access, settings.access_token_minutes * 60)
            db.commit()
        else:
            row = None
    if row is None:
        refresh = request.cookies.get(settings.refresh_cookie_name)
        rotated = rotate_refresh(db, refresh) if refresh else None
        if not rotated:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
        row, access, new_refresh = rotated
        _set_session_cookie(response, settings.session_cookie_name, access, settings.access_token_minutes * 60)
        if new_refresh:
            _set_session_cookie(response, settings.refresh_cookie_name, new_refresh, settings.session_absolute_hours * 3600)
        db.commit()
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if user.disabled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")
    return user


def _set_session_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    settings = get_settings()
    response.set_cookie(
        name,
        value,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def get_mfa_pending_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    settings = get_settings()
    token = request.cookies.get("rs_mfa")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="MFA challenge required")
    try:
        payload = decode_token(token)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA challenge") from exc
    if payload.get("typ") != "mfa_pending":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA challenge")
    user = db.get(User, payload.get("sub"))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if user.disabled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")
    return user


def require_csrf(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    if request.method in SAFE_METHODS:
        return
    settings = get_settings()
    cookie = request.cookies.get(settings.csrf_cookie_name)
    if not csrf_ok(cookie, x_csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")


def require_mfa(user: User = Depends(get_current_user)) -> User:
    if not user.mfa_enabled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="MFA required")
    return user


def staff_role(user: User) -> str:
    settings = get_settings()
    if user.role == "admin" or user.email.lower() in settings.admin_email_set:
        return "admin"
    if user.role == "support":
        return "support"
    return "user"


def require_staff(user: User = Depends(require_mfa)) -> User:
    if staff_role(user) not in {"admin", "support"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff role required")
    return user


def require_admin(user: User = Depends(require_mfa)) -> User:
    if staff_role(user) != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return user


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
