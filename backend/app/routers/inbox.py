import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import InboxMessage, User
from app.schemas import InboxIn
from app.security import verify_hmac_signature
from app.workers.tasks import handle_inbox_message

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/inbox")
async def inbound_inbox(
    request: Request,
    db: Session = Depends(get_db),
    x_raptorscout_signature: str | None = Header(default=None, alias="X-RaptorScout-Signature"),
    x_raptorscout_timestamp: str | None = Header(default=None, alias="X-RaptorScout-Timestamp"),
):
    settings = get_settings()
    raw = await request.body()
    if not x_raptorscout_signature or not x_raptorscout_timestamp:
        raise HTTPException(status_code=401, detail="Missing signature")
    try:
        ts = int(x_raptorscout_timestamp)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid timestamp") from exc
    if abs(int(time.time()) - ts) > 300:
        raise HTTPException(status_code=401, detail="Timestamp skew")
    message = x_raptorscout_timestamp.encode() + b"." + raw
    if not verify_hmac_signature(settings.inbox_webhook_secret, message, x_raptorscout_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")
    payload = InboxIn.model_validate_json(raw)
    user_id = None
    local = payload.recipient.split("@")[0] if payload.recipient else ""
    if local:
        user = db.get(User, local)
        if user:
            user_id = user.id
    row = InboxMessage(
        user_id=user_id,
        recipient=payload.recipient,
        sender=payload.sender,
        subject=payload.subject,
        body=payload.body,
        dkim_pass=payload.dkim_pass,
        spf_pass=payload.spf_pass,
        auth_verified=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    try:
        handle_inbox_message.delay(row.id)
    except Exception:
        handle_inbox_message(row.id)
    return {"id": row.id, "accepted": True}
