from fastapi import APIRouter
from sqlalchemy import text

from app.config import get_settings
from app.db import SessionLocal

router = APIRouter()


@router.get("/defaults")
def public_defaults():
    settings = get_settings()
    return {
        "match_threshold": settings.default_match_threshold,
        "review_floor": settings.default_review_floor,
        "daily_apply_cap": settings.default_daily_apply_cap,
        "auto_approve": settings.default_auto_approve,
    }


@router.get("/health")
def health():
    db_ok = False
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok}
