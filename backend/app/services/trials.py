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
    return {
        "active": active,
        "expired": expired,
        "ends_at": ends.isoformat() if ends else None,
        "application_limit": limit,
        "applications_used": used,
    }


def trial_blocks_apply(user: User) -> bool:
    status = trial_status(user)
    return bool(status["expired"])
