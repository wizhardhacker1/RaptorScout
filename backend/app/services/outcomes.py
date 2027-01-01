from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Application, ApplicationEvent, User
from app.services.notify import notify_user

STATUS_NOTIFY = {"interview", "offer", "rejected"}
ALLOWED = {"applied", "viewed", "interview", "offer", "hired", "rejected", "withdrawn"}
ORDER = ["applied", "viewed", "interview", "offer", "hired"]
TERMINAL = {"hired", "rejected", "withdrawn"}
PRE_SUBMIT = {"queued", "action_required", "needs_login"}


class InvalidTransition(ValueError):
    pass


def can_transition(current: str, new: str) -> bool:
    if current == new:
        return True
    if current in TERMINAL:
        return False
    if new in {"rejected", "withdrawn"}:
        return current in PRE_SUBMIT or current in ORDER
    if current in PRE_SUBMIT:
        return new == "applied"
    if current not in ORDER or new not in ORDER:
        return False
    if new == "hired":
        return current == "offer"
    return ORDER.index(new) > ORDER.index(current)


def record_status(db: Session, user: User, app: Application, status: str, detail: str = "") -> Application:
    if status not in ALLOWED:
        raise InvalidTransition("Unknown application status")
    previous = app.status
    if not can_transition(previous, status):
        raise InvalidTransition(f"Cannot move from {previous} to {status}")
    if previous == status:
        return app
    app.status = status
    db.add(
        ApplicationEvent(
            application_id=app.id,
            user_id=user.id,
            kind="status",
            detail=f"{previous} -> {status}" + (f" ({detail})" if detail else ""),
        )
    )
    if status in STATUS_NOTIFY and previous != status:
        prefs = user.notify_prefs or {}
        if prefs.get(status, True):
            job = app.job
            notify_user(
                db,
                user,
                f"Application {status}",
                f"{job.title} at {job.company} is now {status}.",
                status,
            )
    return app


def history(db: Session, app: Application) -> list[dict]:
    rows = (
        db.query(ApplicationEvent)
        .filter(ApplicationEvent.application_id == app.id)
        .order_by(ApplicationEvent.created_at.asc())
        .all()
    )
    return [
        {"kind": row.kind, "detail": row.detail, "created_at": row.created_at.isoformat() if row.created_at else None}
        for row in rows
    ]
