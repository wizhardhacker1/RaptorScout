from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.crypto import encrypt_secret
from app.db import get_db
from app.deps import client_ip, require_admin, require_csrf
from app.models import AgentToken, Application, Job, User
from app.services.agents import agent_stats
from app.services.review import pdf_hash
from app.services.storage import object_key_for, put_pdf

router = APIRouter(prefix="/admin/agents", tags=["admin-agents"])


class AgentCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class AgentPolicyIn(BaseModel):
    allowed_user_ids: list[str] = Field(default_factory=list)
    allowed_boards: list[str] = Field(default_factory=list)


def _prompt(base: str, agent_id: str, token: str) -> str:
    return "\n".join(
        [
            "You are an application helper for SierraX-RaptorScout.",
            f"Site: {base}",
            f"Agent id: {agent_id}",
            f"Token: {token}",
            "",
            "1. Ask the site for the next application packet.",
            "2. Open the resolved employer apply link and submit with the packet fields. Do not ask SierraX-RaptorScout for job-site passwords.",
            "3. Tell the site whether the application was submitted.",
            "Only use packets this site gives you. If a test packet arrives, confirm you received it and report back.",
        ]
    )


def _view(db: Session, row: AgentToken) -> dict:
    stats = agent_stats(db, row)
    if row.revoked_at:
        status = "Revoked"
    elif row.paused_at:
        status = "Paused"
    elif row.last_used_at:
        status = "Connected"
    else:
        status = "Waiting"
    return {
        "id": row.id,
        "name": row.name,
        "status": status,
        "last_check_in": row.last_used_at.isoformat() if row.last_used_at else None,
        "paused": bool(row.paused_at),
        "revoked": bool(row.revoked_at),
        "allowed_user_ids": row.allowed_user_ids or [],
        "allowed_boards": row.allowed_boards or [],
        "serves": "all opted-in users" if not (row.allowed_user_ids or []) else "selected users",
        **stats,
    }


def _issue(db: Session, admin: User, name: str, allowed_user_ids: list | None = None, allowed_boards: list | None = None) -> tuple[AgentToken, str]:
    secret = secrets.token_urlsafe(32)
    row = AgentToken(
        user_id=admin.id,
        name=name.strip() or "agent",
        token_hash=hashlib.sha256(secret.encode()).hexdigest(),
        secret_encrypted=encrypt_secret(secret),
        scopes=["applications:read", "applications:write"],
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        allowed_user_ids=allowed_user_ids or [],
        allowed_boards=allowed_boards or [],
    )
    db.add(row)
    db.flush()
    return row, secret


@router.get("")
def list_agents(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AgentToken).order_by(AgentToken.created_at.desc()).all()
    return {"agents": [_view(db, row) for row in rows], "base_url": get_settings().public_url.rstrip("/")}


@router.post("")
def create_agent(
    payload: AgentCreateIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row, secret = _issue(db, admin, payload.name)
    audit(db, "agent_token_create", row.id, admin.id, client_ip(request), actor=admin.email)
    db.commit()
    base = get_settings().public_url.rstrip("/")
    return {
        "agent": _view(db, row),
        "token": secret,
        "token_id": row.id,
        "base_url": base,
        "instructions": _prompt(base, row.id, secret),
    }


@router.post("/{agent_id}/pause")
def pause_agent(
    agent_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(AgentToken, agent_id)
    if not row or row.revoked_at:
        raise HTTPException(status_code=404, detail="Agent not found")
    row.paused_at = None if row.paused_at else datetime.now(timezone.utc)
    audit(db, "agent_pause" if row.paused_at else "agent_resume", row.id, admin.id, client_ip(request), actor=admin.email)
    db.commit()
    return _view(db, row)


@router.post("/{agent_id}/revoke")
def revoke_agent(
    agent_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(AgentToken, agent_id)
    if not row:
        raise HTTPException(status_code=404, detail="Agent not found")
    row.revoked_at = datetime.now(timezone.utc)
    audit(db, "agent_token_revoke", row.id, admin.id, client_ip(request), actor=admin.email)
    db.commit()
    return _view(db, row)


@router.post("/{agent_id}/regenerate")
def regenerate_agent(
    agent_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    current = db.get(AgentToken, agent_id)
    if not current:
        raise HTTPException(status_code=404, detail="Agent not found")
    current.revoked_at = datetime.now(timezone.utc)
    row, secret = _issue(db, admin, current.name, current.allowed_user_ids or [], current.allowed_boards or [])
    audit(db, "agent_token_revoke", current.id, admin.id, client_ip(request), actor=admin.email)
    audit(db, "agent_token_create", row.id, admin.id, client_ip(request), actor=admin.email)
    db.commit()
    base = get_settings().public_url.rstrip("/")
    return {
        "agent": _view(db, row),
        "token": secret,
        "token_id": row.id,
        "base_url": base,
        "instructions": _prompt(base, row.id, secret),
    }


@router.put("/{agent_id}/policy")
def set_policy(
    agent_id: str,
    payload: AgentPolicyIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(AgentToken, agent_id)
    if not row or row.revoked_at:
        raise HTTPException(status_code=404, detail="Agent not found")
    row.allowed_user_ids = [item for item in payload.allowed_user_ids if item][:200]
    row.allowed_boards = [item.strip().lower() for item in payload.allowed_boards if item.strip()][:40]
    audit(db, "agent_policy", row.id, admin.id, client_ip(request), actor=admin.email)
    db.commit()
    return _view(db, row)


@router.post("/{agent_id}/test-packet")
def send_test_packet(
    agent_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(AgentToken, agent_id)
    if not row or row.revoked_at or row.paused_at:
        raise HTTPException(status_code=404, detail="Agent not found")
    job = Job(
        source="agent-test",
        external_id=secrets.token_hex(8),
        company="RaptorScout",
        title="Agent connection test",
        location="Remote",
        remote=True,
        url=get_settings().public_url.rstrip("/") + "/docs?page=admin",
        apply_url=get_settings().public_url.rstrip("/") + "/docs?page=admin",
        description="Test packet. Do not apply to a real employer.",
        raw={},
        canonical_key=secrets.token_hex(8),
    )
    db.add(job)
    db.flush()
    app = Application(
        user_id=admin.id,
        job_id=job.id,
        status="queued",
        match_score=0,
        cover_letter="This is a test packet. Confirm you received it, then report the result.",
        action_reason="agent_test",
    )
    db.add(app)
    db.flush()
    pdf = b"%PDF-1.4\n1 0 obj<< /Type /Catalog >>\nendobj\ntrailer<< /Root 1 0 R >>\n%%EOF\n"
    key = object_key_for(admin.id, app.id)
    put_pdf(key, pdf)
    digest = pdf_hash(pdf)
    app.pdf_object_key = key
    app.pdf_sha256 = digest
    app.approved_pdf_sha256 = digest
    audit(db, "agent_test_packet", app.id, admin.id, client_ip(request), application_id=app.id, actor=row.id)
    db.commit()
    return {"sent": True, "application_id": app.id, "message": "Test packet is ready for this agent to pick up."}
