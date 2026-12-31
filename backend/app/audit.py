from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import AuditLog, new_id

GENESIS = "0" * 64


def _aware(when: datetime | None) -> datetime:
    if when is None:
        return datetime.now(timezone.utc)
    if when.tzinfo is None:
        return when.replace(tzinfo=timezone.utc)
    return when


def row_digest(prev_hash: str, row: AuditLog) -> str:
    created = _aware(row.created_at).isoformat()
    material = "|".join(
        [
            prev_hash or GENESIS,
            row.id or "",
            row.user_id or "",
            row.action or "",
            row.detail or "",
            row.ip or "",
            row.purpose or "",
            row.application_id or "",
            row.credential_id or "",
            row.actor or "",
            created,
        ]
    )
    return hashlib.sha256(material.encode()).hexdigest()


def audit(
    db: Session,
    action: str,
    detail: str = "",
    user_id: str | None = None,
    ip: str = "",
    *,
    purpose: str = "",
    application_id: str = "",
    credential_id: str = "",
    actor: str = "",
) -> AuditLog:
    last = db.query(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).first()
    prev = last.row_hash if last and last.row_hash else GENESIS
    row = AuditLog(
        id=new_id(),
        user_id=user_id,
        action=action,
        detail=(detail or "")[:4000],
        ip=(ip or "")[:64],
        purpose=(purpose or "")[:80],
        application_id=(application_id or "")[:36],
        credential_id=(credential_id or "")[:36],
        actor=(actor or "")[:80],
        prev_hash=prev,
        created_at=datetime.now(timezone.utc),
    )
    # Hash before insert so the append-only trigger never needs an UPDATE.
    row.row_hash = row_digest(prev, row)
    db.add(row)
    db.flush()
    return row


def verify_chain(db: Session) -> tuple[bool, str]:
    rows = db.query(AuditLog).order_by(AuditLog.created_at.asc(), AuditLog.id.asc()).all()
    prev = GENESIS
    for row in rows:
        if (row.prev_hash or GENESIS) != prev:
            return False, f"prev hash mismatch at {row.id}"
        expected = row_digest(prev, row)
        if row.row_hash != expected:
            return False, f"row hash mismatch at {row.id}"
        prev = row.row_hash
    return True, "ok"
