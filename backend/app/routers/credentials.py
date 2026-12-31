from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.audit import audit
from app.crypto import current_key_version, decrypt_secret, encrypt_secret
from app.db import get_db
from app.deps import client_ip, require_csrf, require_mfa
from app.models import PortalCredential, User, UserApiKey
from app.schemas import ApiKeyIn, CredentialIn
from app.ssrf import SSRFError, validate_public_url
from app.schemas import WebhookIn
from app.models import OutboundWebhook

router = APIRouter(tags=["vault"])


@router.get("/credentials")
def list_credentials(user: User = Depends(require_mfa), db: Session = Depends(get_db)):
    rows = db.query(PortalCredential).filter(PortalCredential.user_id == user.id).all()
    return [{"id": r.id, "portal": r.portal, "username": r.username, "key_version": r.key_version} for r in rows]


@router.post("/credentials")
def put_credential(
    payload: CredentialIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = (
        db.query(PortalCredential)
        .filter(PortalCredential.user_id == user.id, PortalCredential.portal == payload.portal)
        .one_or_none()
    )
    token = encrypt_secret(payload.password)
    ver = current_key_version()
    if row:
        row.username = payload.username
        row.password_encrypted = token
        row.key_version = ver
    else:
        row = PortalCredential(
            user_id=user.id,
            portal=payload.portal,
            username=payload.username,
            password_encrypted=token,
            key_version=ver,
        )
        db.add(row)
    audit(db, "key_create", row.portal, user.id, purpose="portal_credential", credential_id=row.id, actor="user")
    db.commit()
    return {"id": row.id, "portal": row.portal, "username": row.username}


@router.get("/credentials/{cred_id}/reveal")
def reveal_credential(cred_id: str, request: Request, user: User = Depends(require_mfa), db: Session = Depends(get_db)):
    row = db.get(PortalCredential, cred_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Not found")
    password = decrypt_secret(row.password_encrypted)
    audit(
        db,
        "credential_decrypt",
        row.portal,
        user.id,
        client_ip(request),
        purpose="reveal",
        credential_id=row.id,
        actor="user",
    )
    db.commit()
    return {"password": password}


@router.post("/api-keys")
def put_api_key(
    payload: ApiKeyIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = UserApiKey(
        user_id=user.id,
        name=payload.name,
        secret_encrypted=encrypt_secret(payload.secret),
        key_version=current_key_version(),
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name}


@router.post("/webhooks")
def put_webhook(
    payload: WebhookIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    try:
        validate_public_url(payload.url, allowed_schemes=("https",))
    except SSRFError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = OutboundWebhook(user_id=user.id, url=payload.url)
    db.add(row)
    db.commit()
    return {"id": row.id, "url": row.url}
