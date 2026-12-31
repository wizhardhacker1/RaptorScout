from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import AgentToken, PortalCredential, RecoveryCode, User, UserIntegration
from app.services.integrations import public_view
from app.services.notify import notify_user

router = APIRouter(tags=["vault-status"])

ROTATE_DAYS = 90


def _age_days(when) -> int | None:
    if not when:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0, (datetime.now(timezone.utc) - when).days)


@router.get("/vault/status")
def vault_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = []
    for row in db.query(UserIntegration).filter(UserIntegration.user_id == user.id).all():
        view = public_view(row)
        age = _age_days(row.rotated_at or row.created_at)
        view["kind"] = "integration"
        view["key_age_days"] = age
        view["rotation_due"] = bool(age is not None and age >= ROTATE_DAYS)
        items.append(view)
    for row in db.query(PortalCredential).filter(PortalCredential.user_id == user.id).all():
        age = _age_days(row.created_at)
        items.append(
            {
                "kind": "portal",
                "provider": row.portal,
                "status": "connected",
                "last4": "",
                "key_age_days": age,
                "rotation_due": bool(age is not None and age >= ROTATE_DAYS),
                "last_used_at": None,
                "last_test_at": None,
            }
        )
    tokens = []
    for row in db.query(AgentToken).filter(AgentToken.user_id == user.id).all():
        tokens.append(
            {
                "id": row.id,
                "name": row.name,
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
                "revoked": bool(row.revoked_at),
            }
        )
    remaining = (
        db.query(RecoveryCode)
        .filter(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None))
        .count()
    )
    due = [i for i in items if i.get("rotation_due")]
    if due:
        notify_user(db, user, "Credential renewal due", f"{len(due)} credential(s) are due for rotation.")
        db.commit()
    return {
        "mfa_enabled": user.mfa_enabled,
        "backup_codes_remaining": remaining,
        "items": items,
        "agent_tokens": tokens,
    }
