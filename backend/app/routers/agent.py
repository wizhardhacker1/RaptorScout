from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit import audit
from app.crypto import decrypt_secret
from app.db import get_db
from app.models import AgentReplay, AgentToken, Application, User
from app.security import verify_hmac_signature
from app.services.apply_alerts import emit_apply_alert
from app.services.pipeline import applications_today, submit_application
from app.services.storage import presign_get

router = APIRouter(prefix="/agent", tags=["agent"])


class AgentResultIn(BaseModel):
    application_id: str
    status: str
    reason: str = ""


def _auth_agent(
    request: Request,
    db: Session,
    x_rs_agent_id: str | None,
    x_rs_timestamp: str | None,
    x_rs_signature: str | None,
    body: bytes,
) -> tuple[AgentToken, User]:
    if not x_rs_agent_id or not x_rs_timestamp or not x_rs_signature:
        raise HTTPException(status_code=401, detail="Missing agent signature headers")
    try:
        ts = int(x_rs_timestamp)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid timestamp") from exc
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if abs(now_ms - ts) > 5 * 60 * 1000:
        raise HTTPException(status_code=401, detail="Timestamp skew")
    token = db.get(AgentToken, x_rs_agent_id)
    if not token or token.revoked_at:
        raise HTTPException(status_code=401, detail="Unknown agent")
    expires = token.expires_at
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires and expires < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Agent token expired")
    secret = decrypt_secret(token.secret_encrypted)
    audit(
        db,
        "agent_token_use",
        token.id,
        token.user_id,
        purpose="hmac_verify",
        credential_id=token.id,
        actor=token.id,
    )
    audit(
        db,
        "credential_decrypt",
        "agent_token",
        token.user_id,
        purpose="agent_auth",
        credential_id=token.id,
        actor=token.id,
    )
    message = x_rs_timestamp.encode() + b"." + body
    if not verify_hmac_signature(secret, message, x_rs_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")
    sig = x_rs_signature.lower().removeprefix("sha256=")
    existing = (
        db.query(AgentReplay)
        .filter(AgentReplay.token_id == token.id, AgentReplay.signature == sig)
        .one_or_none()
    )
    if existing:
        raise HTTPException(status_code=401, detail="Replay rejected")
    db.add(AgentReplay(token_id=token.id, signature=sig))
    token.last_used_at = datetime.now(timezone.utc)
    user = db.get(User, token.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Unknown agent")
    db.commit()
    return token, user


@router.post("/heartbeat")
async def heartbeat(
    request: Request,
    db: Session = Depends(get_db),
    x_rs_agent_id: str | None = Header(default=None),
    x_rs_timestamp: str | None = Header(default=None),
    x_rs_signature: str | None = Header(default=None),
):
    body = await request.body()
    token, _user = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    return {"ok": True, "agent_id": token.id}


@router.get("/next")
async def next_job(
    request: Request,
    db: Session = Depends(get_db),
    x_rs_agent_id: str | None = Header(default=None),
    x_rs_timestamp: str | None = Header(default=None),
    x_rs_signature: str | None = Header(default=None),
):
    body = await request.body()
    _token, user = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    prefs = user.preferences
    cap = prefs.daily_apply_cap if prefs else 10
    if applications_today(db, user.id) >= cap:
        raise HTTPException(status_code=429, detail="Daily cap reached")
    app = (
        db.query(Application)
        .filter(
            Application.user_id == user.id,
            Application.status == "queued",
            Application.approved_pdf_sha256 != "",
            Application.pdf_object_key != "",
        )
        .order_by(Application.created_at.asc())
        .first()
    )
    if not app:
        return {"job": None}
    return {
        "application_id": app.id,
        "pdf_sha256": app.approved_pdf_sha256,
        "pdf_url": presign_get(app.pdf_object_key),
        "qa_answers": app.qa_answers or [],
        "cover_letter": app.cover_letter,
        "job": {
            "title": app.job.title,
            "company": app.job.company,
            "url": app.job.url,
            "apply_url": app.job.apply_url,
            "source": app.job.source,
        },
    }


@router.post("/result")
async def result(
    request: Request,
    db: Session = Depends(get_db),
    x_rs_agent_id: str | None = Header(default=None),
    x_rs_timestamp: str | None = Header(default=None),
    x_rs_signature: str | None = Header(default=None),
):
    body = await request.body()
    _token, user = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    payload = AgentResultIn.model_validate_json(body or b"{}")
    app = db.get(Application, payload.application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if not app.approved_pdf_sha256:
        raise HTTPException(status_code=409, detail="Application is not approved")
    if payload.status == "applied":
        prefs = user.preferences
        cap = prefs.daily_apply_cap if prefs else 10
        if applications_today(db, user.id) >= cap:
            raise HTTPException(status_code=429, detail="Daily cap reached")
        app.status = "applied"
        app.submitted_at = datetime.now(timezone.utc)
        app.action_reason = ""
        audit(db, "submission", "agent", user.id, purpose="submit", application_id=app.id, actor=_token.id)
        emit_apply_alert(
            db,
            user,
            "submit_success",
            job_title=app.job.title,
            company=app.job.company,
            score=app.match_score,
            materials_link=f"/api/applications/{app.id}/pdf/download",
        )
    elif payload.status in {"action_required", "failed"}:
        app.status = "action_required"
        app.action_reason = payload.reason or payload.status
        emit_apply_alert(
            db,
            user,
            "submit_failure" if payload.status == "failed" else "action_required",
            job_title=app.job.title,
            company=app.job.company,
            score=app.match_score,
            reason=app.action_reason,
        )
    else:
        raise HTTPException(status_code=400, detail="Invalid status")
    db.commit()
    return {"id": app.id, "status": app.status, "action_reason": app.action_reason}
