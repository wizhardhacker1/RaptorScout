import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.audit import verify_chain
from app.db import get_db
from app.deps import get_current_user, require_admin
from app.models import AuditLog, User

router = APIRouter(tags=["activity"])


def _aware(when: datetime | None) -> datetime | None:
    if when is None:
        return None
    if when.tzinfo is None:
        return when.replace(tzinfo=timezone.utc)
    return when


def _rows(db: Session, user: User | None, action: str, admin: bool):
    q = db.query(AuditLog)
    if not admin:
        q = q.filter(AuditLog.user_id == user.id)
        days = user.audit_retention_days or 365
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        # SQLite stores naive timestamps; compare on the naive UTC value.
        q = q.filter(AuditLog.created_at >= cutoff.replace(tzinfo=None))
    if action:
        q = q.filter(AuditLog.action == action)
    return q.order_by(AuditLog.created_at.desc()).limit(500).all()


def _serialize(row: AuditLog) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "action": row.action,
        "detail": row.detail,
        "purpose": row.purpose,
        "application_id": row.application_id,
        "credential_id": row.credential_id,
        "actor": row.actor,
        "prev_hash": row.prev_hash,
        "row_hash": row.row_hash,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/activity")
def activity(
    action: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = _rows(db, user, action, admin=False)
    ok, status = verify_chain(db)
    return {"chain_ok": ok, "chain_status": status, "retention_days": user.audit_retention_days, "items": [_serialize(r) for r in rows]}


@router.get("/activity.csv")
def activity_csv(action: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = _rows(db, user, action, admin=False)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["created_at", "action", "detail", "purpose", "application_id", "credential_id", "actor", "row_hash"])
    for row in rows:
        writer.writerow([row.created_at, row.action, row.detail, row.purpose, row.application_id, row.credential_id, row.actor, row.row_hash])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv")


@router.get("/admin/activity")
def admin_activity(
    action: str = "",
    user_id: str = Query(default=""),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    rows = q.order_by(AuditLog.created_at.desc()).limit(1000).all()
    ok, status = verify_chain(db)
    return {"chain_ok": ok, "chain_status": status, "items": [_serialize(r) for r in rows]}
