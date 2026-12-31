from app.config import get_settings


def test_public_defaults_match_config(client):
    settings = get_settings()
    body = client.get("/api/defaults").json()
    assert body["match_threshold"] == settings.default_match_threshold
    assert body["review_floor"] == settings.default_review_floor
    assert body["daily_apply_cap"] == settings.default_daily_apply_cap
    assert body["auto_approve"] is settings.default_auto_approve
