from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import AlertQueue, User
from app.services.notify import dispatch_outbound_webhooks, push_notification, send_email, send_sms

EVENTS = ("submit_success", "submit_failure", "action_required", "review_queue")
SECRETISH = re.compile(r"(password|secret|token|api[_-]?key|authorization)\s*[:=]\s*\S+", re.I)

# Test sink for outbound channel deliveries. Production still uses SMTP/SMS/webhooks.
OUTBOX: list[dict] = []


def sanitize_reason(text: str) -> str:
    return SECRETISH.sub("[redacted]", text or "")[:400]


def _prefs(user: User) -> dict:
    prefs = dict(user.notify_prefs or {})
    events = prefs.get("events") or {}
    return {
        "email": bool(prefs.get("email", user.notify_email)),
        "sms": bool(prefs.get("sms", user.notify_sms)),
        "webhook": bool(prefs.get("webhook", True)),
        "events": {name: bool(events.get(name, True)) for name in EVENTS},
    }


def _in_quiet_hours(user: User, now: datetime) -> bool:
    start = (user.quiet_hours_start or "").strip()
    end = (user.quiet_hours_end or "").strip()
    if not start or not end or ":" not in start or ":" not in end:
        return False
    current = now.hour * 60 + now.minute
    sh, sm = [int(x) for x in start.split(":", 1)]
    eh, em = [int(x) for x in end.split(":", 1)]
    start_m = sh * 60 + sm
    end_m = eh * 60 + em
    if start_m == end_m:
        return False
    if start_m < end_m:
        return start_m <= current < end_m
    return current >= start_m or current < end_m


def _deliver(db: Session, user: User, title: str, body: str, event: str, payload: dict) -> None:
    prefs = _prefs(user)
    if prefs["email"]:
        send_email(user.email, title, body)
    if prefs["sms"] and user.phone:
        send_sms(user.phone, f"{title}: {body}")
    if prefs["webhook"]:
        dispatch_outbound_webhooks(db, user, event, payload)
    OUTBOX.append({"user_id": user.id, "event": event, "title": title, "body": body, "payload": payload})


def flush_alerts(db: Session, user: User, *, force: bool = False, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    if not force and _in_quiet_hours(user, now):
        return 0
    window = max(1, int(user.alert_batch_minutes or 15))
    pending = (
        db.query(AlertQueue)
        .filter(AlertQueue.user_id == user.id, AlertQueue.flushed.is_(False))
        .order_by(AlertQueue.created_at.asc())
        .all()
    )
    if not pending:
        return 0
    oldest = pending[0].created_at
    if oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=timezone.utc)
    if not force and now - oldest < timedelta(minutes=window) and len(pending) < 2:
        return 0
    if not force and now - oldest < timedelta(minutes=window):
        # Hold the batch until the window closes once more than one event is waiting,
        # unless the caller forces a flush.
        return 0
    lines = [row.body for row in pending]
    title = pending[0].title if len(pending) == 1 else f"{len(pending)} application updates"
    body = "\n".join(lines)
    _deliver(db, user, title, body, "apply_batch" if len(pending) > 1 else pending[0].event, {"count": len(pending)})
    for row in pending:
        row.flushed = True
    db.flush()
    return len(pending)


def emit_apply_alert(
    db: Session,
    user: User,
    event: str,
    *,
    job_title: str,
    company: str,
    score: int,
    materials_link: str = "",
    reason: str = "",
) -> None:
    if event not in EVENTS:
        event = "action_required"
    safe_reason = sanitize_reason(reason)
    detail = materials_link or safe_reason
    body = f"{job_title} at {company} · score {score}. {detail}".strip()
    push_notification(db, user.id, _title(event), body, kind=event)
    prefs = _prefs(user)
    if not prefs["events"].get(event, True):
        db.flush()
        return
    db.add(
        AlertQueue(
            user_id=user.id,
            event=event,
            title=_title(event),
            body=body,
            payload={
                "job": job_title,
                "company": company,
                "score": score,
                "materials_link": materials_link,
                "reason": safe_reason,
            },
        )
    )
    db.flush()
    flush_alerts(db, user)


def _title(event: str) -> str:
    return {
        "submit_success": "Application submitted",
        "submit_failure": "Application submission failed",
        "action_required": "Action required",
        "review_queue": "Application ready for review",
    }.get(event, "Application update")
