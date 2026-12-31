from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Application, ApplicationEvent, User
from app.services.notify import notify_user

STATUS_NOTIFY = {"interview", "offer", "rejected"}
ALLOWED = {"applied", "viewed", "interview", "offer", "hired", "rejected", "withdrawn"}


def record_status(db: Session, user: User, app: Application, status: str, detail: str = "") -> Application:
    if status not in ALLOWED:
        raise ValueError("Unknown application status")
    previous = app.status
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
