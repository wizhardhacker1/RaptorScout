from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import audit
from app.crypto import decrypt_secret
from app.db import get_db
from app.deps import client_ip, get_current_user, require_csrf, require_mfa
from app.models import AgentToken, PortalCredential, RecoveryCode, User, UserIntegration
from app.services.integrations import load_config, public_view, save_integration
from app.services.notify import notify_user

router = APIRouter(tags=["vault-status"])


class RotateDaysIn(BaseModel):
    days: int = Field(ge=7, le=365)


class RotateSecretIn(BaseModel):
    kind: str = Field(pattern="^(integration|portal)$")
    provider: str = Field(min_length=1, max_length=80)
    secret: str = Field(min_length=1, max_length=4000)
    field: str = Field(default="", max_length=40)


def _age_days(when) -> int | None:
    if not when:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0, (datetime.now(timezone.utc) - when).days)


def _limit(user: User) -> int:
    return user.vault_rotate_days or 90


@router.get("/vault/status")
def vault_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limit = _limit(user)
    items = []
    for row in db.query(UserIntegration).filter(UserIntegration.user_id == user.id).all():
        view = public_view(row)
        age = _age_days(row.rotated_at or row.created_at)
        view["kind"] = "integration"
        view["key_age_days"] = age
        view["key_version"] = row.key_version
        view["rotation_due"] = bool(age is not None and age >= limit)
        items.append(view)
    for row in db.query(PortalCredential).filter(PortalCredential.user_id == user.id).all():
        age = _age_days(row.created_at)
        items.append(
            {
                "kind": "portal",
                "provider": row.portal,
                "status": "connected",
                "last4": "",
                "key_version": row.key_version,
                "key_age_days": age,
                "rotation_due": bool(age is not None and age >= limit),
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
        "rotate_after_days": limit,
        "items": items,
        "agent_tokens": tokens,
    }


@router.put("/vault/rotate-days")
def set_rotate_days(
    payload: RotateDaysIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user.vault_rotate_days = payload.days
    audit(db, "vault_rotate_days", str(payload.days), user.id, client_ip(request), purpose="vault", actor="user")
    db.commit()
    return {"rotate_after_days": user.vault_rotate_days}


@router.post("/vault/rotate")
def rotate_secret_value(
    payload: RotateSecretIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if payload.kind == "integration":
        row = (
            db.query(UserIntegration)
            .filter(UserIntegration.user_id == user.id, UserIntegration.provider == payload.provider)
            .one_or_none()
        )
        if not row:
            raise HTTPException(status_code=404, detail="Secret not found")
        config = load_config(row)
        field = payload.field or next((key for key in ("api_key", "app_key", "password", "auth_token") if key in config), "")
        if not field:
            raise HTTPException(status_code=400, detail="This secret has no rotatable field")
        previous_version = row.key_version
        config[field] = payload.secret
        saved = save_integration(db, user.id, payload.provider, config)
        verified = load_config(saved)
        if verified.get(field) != payload.secret:
            raise HTTPException(status_code=500, detail="Rotated secret could not be verified")
        audit(
            db,
            "key_rotate",
            f"{payload.provider} v{previous_version}->v{saved.key_version}",
            user.id,
            client_ip(request),
            purpose="vault_rotate",
            credential_id=saved.id,
            actor="user",
        )
        db.commit()
        view = public_view(saved)
        view["verified"] = True
        view["retired_version"] = previous_version
        return view

    row = (
        db.query(PortalCredential)
        .filter(PortalCredential.user_id == user.id, PortalCredential.portal == payload.provider)
        .one_or_none()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Secret not found")
    from app.crypto import current_key_version, encrypt_secret

    previous_version = row.key_version
    row.password_encrypted = encrypt_secret(payload.secret)
    row.key_version = current_key_version()
    if decrypt_secret(row.password_encrypted) != payload.secret:
        raise HTTPException(status_code=500, detail="Rotated secret could not be verified")
    audit(
        db,
        "key_rotate",
        f"{payload.provider} v{previous_version}->v{row.key_version}",
        user.id,
        client_ip(request),
        purpose="vault_rotate",
        credential_id=row.id,
        actor="user",
    )
    db.commit()
    return {"kind": "portal", "provider": row.portal, "key_version": row.key_version, "verified": True, "retired_version": previous_version}
