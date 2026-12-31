from pathlib import Path

from app.config import get_settings


def test_frontend_fallback_defaults_match_config():
    settings = get_settings()
    source = (Path(__file__).resolve().parents[2] / "frontend" / "components" / "AuthCard.tsx").read_text()
    assert f"match_threshold: {settings.default_match_threshold}" in source
    assert f"review_floor: {settings.default_review_floor}" in source
    assert f"daily_apply_cap: {settings.default_daily_apply_cap}" in source
    assert "auto_approve: true" in source
