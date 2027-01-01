from __future__ import annotations

import hashlib
import io
import secrets
import time
from datetime import datetime, timedelta, timezone

import qrcode
from qrcode.image.svg import SvgPathImage
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.crypto import encrypt_secret, decrypt_secret
from app.db import get_db
from app.deps import client_ip, get_current_user, get_mfa_pending_user, require_csrf, staff_role
from app.models import JobPreference, PasswordResetToken, RecoveryCode, Resume, User
from app.services.avatar import MAX_AVATAR_BYTES, reencode_avatar
from app.services.notify import send_email
from app.services.storage import get_bytes, put_bytes
from app.schemas import (
    LoginIn,
    MFACodeIn,
    PasswordChangeIn,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RecoveryIn,
    RecoveryRegenIn,
    RegisterIn,
)
from app.services.trials import trial_status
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


def _issue_session(response: Response, user: User, db: Session) -> None:
    from app.services.sessions import start_session

    settings = get_settings()
    _row, token, refresh = start_session(db, user)
    db.commit()
    _set_cookie(response, settings.session_cookie_name, token, httponly=True, max_age=settings.access_token_minutes * 60)
    _set_cookie(response, settings.refresh_cookie_name, refresh, httponly=True, max_age=settings.session_absolute_hours * 3600)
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
        "role": staff_role(user),
        "must_change_password": user.must_change_password,
        "disabled": user.disabled,
        "has_avatar": bool(user.avatar_key),
        "trial": trial_status(user),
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
    _issue_session(response, user, db)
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
    if user.disabled:
        raise HTTPException(status_code=403, detail="Account disabled")
    user.failed_logins = 0
    user.locked_until = None
    audit(db, "login_password_ok", user.email, user.id, client_ip(request))
    db.commit()
    if user.must_change_password:
        _issue_session(response, user, db)
        return {"mfa_required": False, "user": _user_payload(user), "next": "/change-password"}
    if user.mfa_enabled:
        pending = create_token({"sub": user.id, "typ": "mfa_pending"}, settings.mfa_pending_minutes)
        _set_cookie(response, "rs_mfa", pending, httponly=True, max_age=settings.mfa_pending_minutes * 60)
        _issue_csrf(response)
        return {"mfa_required": True, "next": "/mfa/verify"}
    _issue_session(response, user, db)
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
def logout(request: Request, response: Response, db: Session = Depends(get_db), _: None = Depends(require_csrf)):
    from app.models import AuthSession
    from app.services.sessions import hash_refresh, utcnow

    settings = get_settings()
    refresh = request.cookies.get(settings.refresh_cookie_name)
    if refresh:
        row = db.query(AuthSession).filter(AuthSession.refresh_hash == hash_refresh(refresh)).one_or_none()
        if row:
            row.revoked_at = utcnow()
            db.commit()
    for name in (settings.session_cookie_name, settings.refresh_cookie_name, settings.csrf_cookie_name, "rs_mfa"):
        response.delete_cookie(name, path="/")
    return {"ok": True}


@router.post("/refresh")
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db), _: None = Depends(require_csrf)):
    from app.services.sessions import rotate_refresh

    settings = get_settings()
    presented = request.cookies.get(settings.refresh_cookie_name) or ""
    rotated = rotate_refresh(db, presented) if presented else None
    if not rotated:
        raise HTTPException(status_code=401, detail="Session expired")
    _row, access, new_refresh = rotated
    _set_cookie(response, settings.session_cookie_name, access, httponly=True, max_age=settings.access_token_minutes * 60)
    if new_refresh:
        _set_cookie(response, settings.refresh_cookie_name, new_refresh, httponly=True, max_age=settings.session_absolute_hours * 3600)
    db.commit()
    return {"ok": True}


@router.get("/session")
def session_status(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import AuthSession
    from app.security import decode_token

    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name) or ""
    sid = ""
    try:
        sid = str(decode_token(token).get("sid") or "")
    except Exception:
        sid = ""
    row = db.get(AuthSession, sid) if sid else None
    if not row:
        refresh = request.cookies.get(settings.refresh_cookie_name) or ""
        from app.services.sessions import hash_refresh

        row = db.query(AuthSession).filter(AuthSession.refresh_hash == hash_refresh(refresh)).one_or_none() if refresh else None
    idle_expires = None
    absolute = None
    if row:
        idle_expires = (row.last_seen_at + timedelta(minutes=settings.session_idle_minutes)).isoformat()
        absolute = row.absolute_expires_at.isoformat() if row.absolute_expires_at else None
    return {
        "idle_expires_at": idle_expires,
        "absolute_expires_at": absolute,
        "idle_minutes": settings.session_idle_minutes,
        "warn_seconds": 120,
    }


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
    _issue_session(response, user, db)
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
    _issue_session(response, user, db)
    audit(db, "mfa_recovery", user.email, user.id)
    db.commit()
    return {"user": _user_payload(user), "next": "/tracker"}


_RESET_HITS: dict[str, list[float]] = {}


def _rate_limited(key: str, limit: int, window: int = 3600) -> bool:
    now = time.time()
    hits = [stamp for stamp in _RESET_HITS.get(key, []) if now - stamp < window]
    if len(hits) >= limit:
        _RESET_HITS[key] = hits
        return True
    hits.append(now)
    _RESET_HITS[key] = hits
    return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _consume_second_factor(db: Session, user: User, code: str) -> bool:
    if user.mfa_enabled and user.mfa_secret_encrypted and verify_totp(decrypt_secret(user.mfa_secret_encrypted), code):
        return True
    rows = db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)).all()
    for row in rows:
        if verify_recovery_code(code, row.code_hash):
            row.used_at = datetime.now(timezone.utc)
            return True
    return False


@router.get("/password-reset")
def password_reset_status():
    configured = bool(get_settings().smtp_host)
    return {
        "smtp_configured": configured,
        "message": "" if configured else "Ask an administrator to reset your password.",
    }


@router.post("/password-reset")
def password_reset_request(
    payload: PasswordResetRequestIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    settings = get_settings()
    generic = {
        "ok": True,
        "smtp_configured": bool(settings.smtp_host),
        "message": (
            "If an account exists for that address, a reset link was sent."
            if settings.smtp_host
            else "Ask an administrator to reset your password."
        ),
    }
    ip = client_ip(request)
    email = payload.email.lower()
    if _rate_limited(f"ip:{ip}", 20) or _rate_limited(f"email:{email}", 5):
        raise HTTPException(status_code=429, detail="Too many reset requests. Try again later.")
    if not settings.smtp_host:
        return generic
    user = db.query(User).filter(User.email == email).one_or_none()
    if user and not user.disabled and user.mfa_enabled:
        now = datetime.now(timezone.utc)
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": now})
        raw = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_token_hash(raw),
                expires_at=now + timedelta(minutes=30),
            )
        )
        db.commit()
        link = f"{settings.public_url.rstrip('/')}/reset-password?token={raw}"
        send_email(
            user.email,
            "SierraX-RaptorScout password reset",
            "Use this single-use link within 30 minutes, then enter your authenticator or recovery code:\n" + link,
        )
        audit(db, "password_reset_requested", user.email, user.id, ip)
        db.commit()
    return generic


@router.post("/password-reset/confirm")
def password_reset_confirm(
    payload: PasswordResetConfirmIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if _rate_limited(f"confirm:{client_ip(request)}", 20):
        raise HTTPException(status_code=429, detail="Too many reset requests. Try again later.")
    row = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == _token_hash(payload.token)).one_or_none()
    now = datetime.now(timezone.utc)
    expires = row.expires_at if row else None
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if not row or row.used_at is not None or expires is None or expires < now:
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired")
    user = db.get(User, row.user_id)
    if not user or user.disabled or not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired")
    if not _consume_second_factor(db, user, payload.code):
        raise HTTPException(status_code=401, detail="Authenticator or recovery code required")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    row.used_at = now
    audit(db, "password_reset_completed", user.email, user.id, client_ip(request))
    db.commit()
    return {"ok": True}


@router.post("/mfa/recovery-codes")
def regenerate_recovery_codes(
    payload: RecoveryRegenIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA is not enabled")
    if not _consume_second_factor(db, user, payload.code):
        raise HTTPException(status_code=401, detail="Authenticator or recovery code required")
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    codes = generate_recovery_codes()
    for code in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=hash_recovery_code(code)))
    audit(db, "recovery_codes_regenerated", user.email, user.id)
    db.commit()
    return {"recovery_codes": codes}


@router.post("/avatar")
async def upload_avatar(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
    file: UploadFile = File(...),
):
    data = await file.read(MAX_AVATAR_BYTES + 1)
    try:
        encoded = reencode_avatar(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Image processing is unavailable") from exc
    key = f"users/{user.id}/avatar.jpg"
    put_bytes(key, encoded, "image/jpeg")
    user.avatar_key = key
    audit(db, "avatar_updated", user.email, user.id)
    db.commit()
    return {"ok": True, "has_avatar": True}


@router.get("/avatar")
def get_avatar(user: User = Depends(get_current_user)):
    if not user.avatar_key or not user.avatar_key.startswith(f"users/{user.id}/"):
        raise HTTPException(status_code=404, detail="No profile picture")
    data = get_bytes(user.avatar_key)
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
