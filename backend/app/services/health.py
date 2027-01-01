from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import SourceHealth

SECRETISH = re.compile(r"(key|token|secret|password|authorization)=?[^&\s]+", re.I)


def sanitize_error(message: str) -> str:
    text = SECRETISH.sub("[redacted]", message or "")
    return text[:300]


def record_source_run(
    db: Session,
    *,
    user_id: str | None,
    source: str,
    mode: str,
    jobs_found: int,
    error: str = "",
    rate_limited: bool = False,
    key_configured: bool = False,
) -> SourceHealth:
    row = (
        db.query(SourceHealth)
        .filter(SourceHealth.user_id == user_id, SourceHealth.source == source)
        .one_or_none()
    )
    if not row:
        row = SourceHealth(user_id=user_id, source=source)
        db.add(row)
    row.mode = mode
    row.last_run_at = datetime.now(timezone.utc)
    row.rate_limited = rate_limited
    row.key_configured = key_configured
    if error:
        row.error_count = (row.error_count or 0) + 1
        row.consecutive_failures = (row.consecutive_failures or 0) + 1
        row.last_error = sanitize_error(error)
    else:
        row.success_count = (row.success_count or 0) + 1
        row.consecutive_failures = 0
        row.last_error = ""
        row.jobs_24h = jobs_found
        row.jobs_7d = (row.jobs_7d or 0) + jobs_found
    db.flush()
    return row
