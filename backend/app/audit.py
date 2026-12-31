from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(db: Session, action: str, detail: str = "", user_id: str | None = None, ip: str = "") -> None:
    db.add(AuditLog(user_id=user_id, action=action, detail=detail[:4000], ip=ip[:64]))
