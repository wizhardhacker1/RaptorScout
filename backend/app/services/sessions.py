"""Sliding idle sessions with rotating refresh tokens."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuthSession, User
from app.security import create_token

REFRESH_GRACE_SECONDS = 20


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(when: datetime | None) -> datetime | None:
    if when is None:
        return None
    if when.tzinfo is None:
        return when.replace(tzinfo=timezone.utc)
    return when


def hash_refresh(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_alive(row: AuthSession, now: datetime | None = None) -> bool:
    now = now or utcnow()
    if row.revoked_at:
        return False
    absolute = _aware(row.absolute_expires_at)
    last_seen = _aware(row.last_seen_at)
    idle = timedelta(minutes=get_settings().session_idle_minutes)
    return bool(absolute and last_seen and absolute > now and last_seen + idle > now)


def start_session(db: Session, user: User) -> tuple[AuthSession, str, str]:
    settings = get_settings()
    now = utcnow()
    refresh = secrets.token_urlsafe(32)
    row = AuthSession(
        user_id=user.id,
        refresh_hash=hash_refresh(refresh),
        created_at=now,
        last_seen_at=now,
        absolute_expires_at=now + timedelta(hours=settings.session_absolute_hours),
    )
    db.add(row)
    db.flush()
    access = create_token({"sub": user.id, "typ": "session", "sid": row.id}, settings.access_token_minutes)
    return row, access, refresh


def touch_session(db: Session, row: AuthSession) -> str:
    settings = get_settings()
    row.last_seen_at = utcnow()
    db.flush()
    return create_token({"sub": row.user_id, "typ": "session", "sid": row.id}, settings.access_token_minutes)


def rotate_refresh(db: Session, presented: str) -> tuple[AuthSession, str, str] | None:
    digest = hash_refresh(presented)
    row = db.query(AuthSession).filter(AuthSession.refresh_hash == digest).one_or_none()
    reused = False
    if row is None:
        row = db.query(AuthSession).filter(AuthSession.previous_refresh_hash == digest).one_or_none()
        reused = row is not None
    if row is None or not session_alive(row):
        return None
    now = utcnow()
    if reused:
        rotated = _aware(row.rotated_at)
        if not rotated or (now - rotated).total_seconds() > REFRESH_GRACE_SECONDS:
            row.revoked_at = now
            db.flush()
            return None
        access = touch_session(db, row)
        return row, access, ""
    refresh = secrets.token_urlsafe(32)
    row.previous_refresh_hash = row.refresh_hash
    row.refresh_hash = hash_refresh(refresh)
    row.rotated_at = now
    access = touch_session(db, row)
    return row, access, refresh
