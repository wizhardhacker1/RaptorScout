from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import require_admin
from app.models import User, UserIntegration
from app.services.system import system_status

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/system")
def admin_system(_user: User = Depends(require_admin)):
    return system_status()


@router.get("/ai-status")
def admin_ai_status(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    settings = get_settings()
    user_key = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user.id, UserIntegration.provider == "llm")
        .one_or_none()
    )
    configured = bool(settings.llm_api_key) or bool(user_key and user_key.config_encrypted)
    forced = settings.llm_force_mock or settings.testing
    return {
        "configured": configured and not forced,
        "banner": "" if configured and not forced else "AI not configured",
    }
