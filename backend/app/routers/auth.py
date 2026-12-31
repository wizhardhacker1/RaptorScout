from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import qrcode
from qrcode.image.svg import SvgPathImage
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.crypto import encrypt_secret, decrypt_secret
from app.db import get_db
from app.deps import client_ip, get_current_user, get_mfa_pending_user, require_csrf
from app.models import JobPreference, RecoveryCode, Resume, User
from app.schemas import LoginIn, MFACodeIn, PasswordChangeIn, RecoveryIn, RegisterIn
from app.security import (
    create_token,
    generate_recovery_codes,
    hash_password,
    hash_recovery_code,
    new_csrf_token,
    new_totp_secret,
    totp_uri,
    verify_password,
    verify_recovery_code,
    verify_totp,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookie(response: Response, name: str, value: str, *, httponly: bool, max_age: int) -> None:
    settings = get_settings()
    response.set_cookie(
        name,
        value,
        httponly=httponly,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _issue_csrf(response: Response) -> str:
    settings = get_settings()
    token = new_csrf_token()
    _set_cookie(response, settings.csrf_cookie_name, token, httponly=False, max_age=60 * 60 * 12)
    return token


def _issue_session(response: Response, user: User) -> None:
    settings = get_settings()
    token = create_token({"sub": user.id, "typ": "session"}, settings.access_token_minutes)
    _set_cookie(response, settings.session_cookie_name, token, httponly=True, max_age=settings.access_token_minutes * 60)
    _issue_csrf(response)


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "mfa_enabled": user.mfa_enabled,
        "onboarding_complete": user.onboarding_complete,
        "auto_apply_enabled": user.auto_apply_enabled,
        "review_queue_enabled": user.review_queue_enabled,
        "role": user.role,
        "must_change_password": user.must_change_password,
        "proxy_inbox": f"{user.id}@{get_settings().proxy_domain}",
    }


@router.get("/csrf")
def csrf(response: Response):
    token = _issue_csrf(response)
    return {"csrf_token": token}


@router.post("/register")
def register(payload: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db), _: None = Depends(require_csrf)):
    if db.query(User).filter(User.email == payload.email.lower()).one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")
    email = payload.email.lower()
    role = "admin" if email in get_settings().admin_email_set else "user"
    user = User(email=email, password_hash=hash_password(payload.password), full_name=payload.full_name, role=role)
    db.add(user)
    db.flush()
    db.add(Resume(user_id=user.id, email=user.email))
    db.add(JobPreference(user_id=user.id))
    audit(db, "register", user.email, user.id, client_ip(request))
    db.commit()
    db.refresh(user)
    _issue_session(response, user)
    return {"user": _user_payload(user), "next": "/mfa/setup"}


@router.post("/login")
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db), _: None = Depends(require_csrf)):
    settings = get_settings()
    user = db.query(User).filter(User.email == payload.email.lower()).one_or_none()
    now = datetime.now(timezone.utc)
    locked_until = user.locked_until if user else None
    if locked_until is not None and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=timezone.utc)
    if user and locked_until and locked_until > now:
        raise HTTPException(status_code=423, detail="Account locked. Try again later.")
    if not user or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_logins += 1
            if user.failed_logins >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
                user.failed_logins = 0
            audit(db, "login_failed", user.email, user.id, client_ip(request))
            db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")
    user.failed_logins = 0
    user.locked_until = None
    audit(db, "login_password_ok", user.email, user.id, client_ip(request))
    db.commit()
    if user.must_change_password:
        _issue_session(response, user)
        return {"mfa_required": False, "user": _user_payload(user), "next": "/change-password"}
    if user.mfa_enabled:
        pending = create_token({"sub": user.id, "typ": "mfa_pending"}, settings.mfa_pending_minutes)
        _set_cookie(response, "rs_mfa", pending, httponly=True, max_age=settings.mfa_pending_minutes * 60)
        _issue_csrf(response)
        return {"mfa_required": True, "next": "/mfa/verify"}
    _issue_session(response, user)
    return {"mfa_required": False, "user": _user_payload(user), "next": "/mfa/setup"}


@router.post("/password")
def change_password(
    payload: PasswordChangeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Choose a new password")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    audit(db, "password_changed", user.email, user.id)
    db.commit()
    nxt = "/mfa/setup" if not user.mfa_enabled else ("/onboarding" if not user.onboarding_complete else "/tracker")
    return {"ok": True, "next": nxt}


@router.post("/logout")
def logout(response: Response, _: None = Depends(require_csrf)):
    settings = get_settings()
    for name in (settings.session_cookie_name, settings.csrf_cookie_name, "rs_mfa"):
        response.delete_cookie(name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": _user_payload(user)}


@router.post("/mfa/setup")
def mfa_setup(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db), _: None = Depends(require_csrf)):
    if user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA already enabled")
    secret = new_totp_secret()
    user.mfa_secret_encrypted = encrypt_secret(secret)
    db.commit()
    uri = totp_uri(secret, user.email)
    img = qrcode.make(uri, image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    qr_svg = buf.getvalue().decode("utf-8")
    _issue_csrf(response)
    return {"secret": secret, "otpauth_url": uri, "qr_svg": qr_svg}


@router.post("/mfa/verify-setup")
def mfa_verify_setup(
    payload: MFACodeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if not user.mfa_secret_encrypted:
        raise HTTPException(status_code=400, detail="MFA setup has not started")
    secret = decrypt_secret(user.mfa_secret_encrypted)
    if not verify_totp(secret, payload.code):
        raise HTTPException(status_code=400, detail="Invalid authenticator code")
    user.mfa_enabled = True
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    codes = generate_recovery_codes()
    for code in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=hash_recovery_code(code)))
    audit(db, "mfa_enabled", user.email, user.id)
    db.commit()
    return {"mfa_enabled": True, "recovery_codes": codes}


@router.post("/mfa/verify")
def mfa_verify(
    payload: MFACodeIn,
    response: Response,
    user: User = Depends(get_mfa_pending_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if not user.mfa_enabled or not user.mfa_secret_encrypted:
        raise HTTPException(status_code=400, detail="MFA is not enabled")
    secret = decrypt_secret(user.mfa_secret_encrypted)
    if not verify_totp(secret, payload.code):
        raise HTTPException(status_code=401, detail="Invalid authenticator code")
    response.delete_cookie("rs_mfa", path="/")
    _issue_session(response, user)
    audit(db, "mfa_verified", user.email, user.id)
    db.commit()
    nxt = "/onboarding" if not user.onboarding_complete else "/tracker"
    return {"user": _user_payload(user), "next": nxt}


@router.post("/mfa/recovery")
def mfa_recovery(
    payload: RecoveryIn,
    response: Response,
    user: User = Depends(get_mfa_pending_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    codes = db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)).all()
    matched = None
    for row in codes:
        if verify_recovery_code(payload.code, row.code_hash):
            matched = row
            break
    if not matched:
        raise HTTPException(status_code=401, detail="Invalid recovery code")
    matched.used_at = datetime.now(timezone.utc)
    response.delete_cookie("rs_mfa", path="/")
    _issue_session(response, user)
    audit(db, "mfa_recovery", user.email, user.id)
    db.commit()
    return {"user": _user_payload(user), "next": "/tracker"}
