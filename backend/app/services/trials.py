from __future__ import annotations

from datetime import datetime, timezone

from app.models import User


def _aware(when: datetime | None) -> datetime | None:
    if when is None:
        return None
    if when.tzinfo is None:
        return when.replace(tzinfo=timezone.utc)
    return when


def trial_status(user: User) -> dict:
    ends = _aware(user.trial_ends_at)
    limit = user.trial_application_limit
    used = user.trial_applications_used or 0
    active = False
    expired = False
    if ends is not None or limit is not None:
        time_ok = ends is None or ends > datetime.now(timezone.utc)
        count_ok = limit is None or used < limit
        active = time_ok and count_ok
        expired = not active
    days_left = None
    if ends is not None:
        seconds = (ends - datetime.now(timezone.utc)).total_seconds()
        days_left = max(0, int((seconds + 86399) // 86400)) if seconds > 0 else 0
    applications_left = None if limit is None else max(0, limit - used)
    if ends is None and limit is None:
        label = "No trial"
    elif expired:
        label = "Trial expired"
    else:
        parts = []
        if days_left is not None:
            parts.append(f"{days_left} days left")
        if applications_left is not None:
            parts.append(f"{applications_left} applications left")
        label = "Trial: " + ", ".join(parts) if parts else "Trial active"
    return {
        "active": active,
        "expired": expired,
        "ends_at": ends.isoformat() if ends else None,
        "application_limit": limit,
        "applications_used": used,
        "days": user.trial_days if user.trial_days is not None else days_left,
        "days_left": days_left,
        "applications_left": applications_left,
        "label": label,
    }


def trial_blocks_apply(user: User) -> bool:
    status = trial_status(user)
    return bool(status["expired"])
