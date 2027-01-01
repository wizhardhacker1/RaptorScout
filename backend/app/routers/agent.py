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
from app.services.agents import packet_allowed
from app.services.apply_alerts import emit_apply_alert
from app.services.pipeline import applications_today
from app.services.resolve import form_fields_for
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
) -> AgentToken:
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
    if token.paused_at:
        raise HTTPException(status_code=403, detail="Agent is paused")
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
    db.commit()
    return token


def _packet(db: Session, user: User, app: Application) -> dict:
    from app.models import Resume
    from app.services.tailor import resume_to_dict

    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    profile = resume_to_dict(resume, user) if resume else {"full_name": user.full_name, "email": user.email, "phone": user.phone}
    job = app.job
    apply_url = job.resolved_apply_url or job.apply_url
    return {
        "application_id": app.id,
        "claim_id": app.agent_claim_id,
        "pdf_sha256": app.approved_pdf_sha256,
        "pdf_url": presign_get(app.pdf_object_key) if app.pdf_object_key else "",
        "qa_answers": app.qa_answers or [],
        "cover_letter": app.cover_letter,
        "behavioral_answers": (resume.behavioral_qa if resume else []) or [],
        "profile": {
            "full_name": user.full_name,
            "email": user.email,
            "phone": profile.get("phone") or user.phone,
            "location": profile.get("location") or "",
            "website": profile.get("website") or "",
        },
        "job": {
            "title": job.title,
            "company": job.company,
            "url": job.url,
            "apply_url": apply_url,
            "resolved_apply_url": job.resolved_apply_url,
            "ats_type": job.ats_type,
            "source": job.source,
            "form_fields": form_fields_for(job.ats_type),
        },
    }


_AGENT_HITS: dict[str, list[float]] = {}


def _limit_agent(token_id: str) -> None:
    import time

    now = time.time()
    hits = [stamp for stamp in _AGENT_HITS.get(token_id, []) if now - stamp < 60]
    if len(hits) >= 30:
        _AGENT_HITS[token_id] = hits
        raise HTTPException(status_code=429, detail="Too many agent requests. Try again later.")
    hits.append(now)
    _AGENT_HITS[token_id] = hits


def _next_packet(db: Session, token: AgentToken, *, claim: bool) -> dict:
    claimed = (
        db.query(Application)
        .filter(Application.agent_claim_id == token.id, Application.status == "queued")
        .order_by(Application.agent_claimed_at.asc())
        .all()
    )
    for app in claimed:
        if packet_allowed(db, token, app):
            user = db.get(User, app.user_id)
            if user:
                return _packet(db, user, app)
    rows = (
        db.query(Application)
        .filter(
            Application.status == "queued",
            Application.approved_pdf_sha256 != "",
            Application.pdf_object_key != "",
            Application.agent_claim_id == "",
        )
        .order_by(Application.created_at.asc())
        .all()
    )
    for app in rows:
        if not packet_allowed(db, token, app):
            continue
        user = db.get(User, app.user_id)
        if not user:
            continue
        prefs = user.preferences
        cap = prefs.daily_apply_cap if prefs else 10
        if applications_today(db, user.id) >= cap:
            continue
        if claim:
            app.agent_claim_id = token.id
            app.agent_claimed_at = datetime.now(timezone.utc)
            audit(db, "agent_claim", app.id, user.id, purpose="agent_handoff", application_id=app.id, actor=token.id)
            db.commit()
            db.refresh(app)
        return _packet(db, user, app)
    return {"job": None}


@router.post("/heartbeat")
async def heartbeat(
    request: Request,
    db: Session = Depends(get_db),
    x_rs_agent_id: str | None = Header(default=None),
    x_rs_timestamp: str | None = Header(default=None),
    x_rs_signature: str | None = Header(default=None),
):
    body = await request.body()
    token = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    _limit_agent(token.id)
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
    token = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    _limit_agent(token.id)
    return _next_packet(db, token, claim=False)


@router.post("/claim")
async def claim_job(
    request: Request,
    db: Session = Depends(get_db),
    x_rs_agent_id: str | None = Header(default=None),
    x_rs_timestamp: str | None = Header(default=None),
    x_rs_signature: str | None = Header(default=None),
):
    body = await request.body()
    token = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    _limit_agent(token.id)
    return _next_packet(db, token, claim=True)


@router.post("/result")
async def result(
    request: Request,
    db: Session = Depends(get_db),
    x_rs_agent_id: str | None = Header(default=None),
    x_rs_timestamp: str | None = Header(default=None),
    x_rs_signature: str | None = Header(default=None),
):
    body = await request.body()
    token = _auth_agent(request, db, x_rs_agent_id, x_rs_timestamp, x_rs_signature, body)
    _limit_agent(token.id)
    payload = AgentResultIn.model_validate_json(body or b"{}")
    app = db.get(Application, payload.application_id)
    if not app or not packet_allowed(db, token, app):
        raise HTTPException(status_code=404, detail="Application not found")
    user = db.get(User, app.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Application not found")
    if app.agent_claim_id and app.agent_claim_id != token.id:
        raise HTTPException(status_code=409, detail="Application is claimed by another agent token")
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
        app.applied_by_agent = token.name
        if not app.agent_claim_id:
            app.agent_claim_id = token.id
        audit(db, "submission", "agent", user.id, purpose="submit", application_id=app.id, actor=token.id)
        emit_apply_alert(
            db,
            user,
            "submit_success",
            job_title=app.job.title,
            company=app.job.company,
            score=app.match_score,
            materials_link=f"/api/applications/{app.id}/pdf/download",
        )
    elif payload.status in {"interview", "offer", "hired", "rejected", "viewed"}:
        from app.services.outcomes import InvalidTransition, record_status

        try:
            record_status(db, user, app, payload.status, "agent")
        except InvalidTransition as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        audit(db, "agent_outcome", payload.status, user.id, purpose="agent_handoff", application_id=app.id, actor=token.id)
    elif payload.status in {"action_required", "failed"}:
        app.status = "action_required"
        app.action_reason = payload.reason or payload.status
        audit(db, "agent_result", payload.status, user.id, purpose="agent_handoff", application_id=app.id, actor=token.id)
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
