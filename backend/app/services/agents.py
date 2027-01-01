"""Platform agent eligibility and packet scope."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AgentToken, Application, Job, User
from app.services.billing import get_settings_row, user_accepted

APPLIED_STATUSES = {"applied", "viewed", "interview", "offer", "hired"}


def user_can_receive_agent(db: Session, user: User) -> bool:
    if user.disabled or not user.auto_apply_enabled:
        return False
    billing = get_settings_row(db)
    if billing.enabled and not user_accepted(user, billing):
        return False
    return True


def agent_serves(token: AgentToken, user: User, job: Job) -> bool:
    allowed_users = [str(item) for item in (token.allowed_user_ids or []) if item]
    if allowed_users and user.id not in allowed_users:
        return False
    allowed_boards = [str(item).lower() for item in (token.allowed_boards or []) if item]
    if allowed_boards:
        boards = {str(job.source or "").lower(), str(job.ats_type or "").lower()}
        if boards.isdisjoint(allowed_boards):
            return False
    return True


def packet_allowed(db: Session, token: AgentToken, app: Application) -> bool:
    if app.status == "needs_login":
        return False
    job = app.job
    user = db.get(User, app.user_id)
    if not job or not user:
        return False
    if job.source == "agent-test":
        return True
    if job.needs_login:
        return False
    return user_can_receive_agent(db, user) and agent_serves(token, user, job)


def agent_stats(db: Session, token: AgentToken) -> dict[str, int]:
    rows = db.query(Application).filter(Application.agent_claim_id == token.id).all()
    applied = sum(1 for row in rows if row.status in APPLIED_STATUSES)
    failed = sum(1 for row in rows if row.status == "action_required")
    return {"packets_claimed": len(rows), "packets_applied": applied, "packets_failed": failed}
