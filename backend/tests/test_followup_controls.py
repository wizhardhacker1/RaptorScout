import pyotp

from app.services.resume_parse import profile_from_text
from app.services.tailor import tailor_resume
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _user(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Follow User"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def test_profile_from_text_keeps_experience_facts():
    text = "Alex Rivera\nExperience\nSoftware Engineer, Orbit, 2021-2026\n- Built FastAPI services\nEducation\nState College Associate's degree 2020\nSkills: Python, FastAPI"
    profile = profile_from_text(text)
    assert profile["experience"]
    assert profile["experience"][0]["company"] == "Orbit"
    assert "Python" in profile["skills"]


def test_tailor_does_not_invent_skills():
    resume = {
        "headline": "Engineer",
        "summary_html": "<p>Builds APIs.</p>",
        "skills": ["python", "fastapi"],
        "experience": [{"title": "Engineer", "company": "Orbit", "dates": "2021-2026", "bullets": ["Built APIs"]}],
        "education": [],
    }
    tailored = tailor_resume(resume, {"title": "Python engineer", "company": "Aether", "description": "python fastapi"})
    assert set(tailored["skills"]) <= {"python", "fastapi"}
    assert tailored["experience"][0]["company"] == "Orbit"
    assert tailored["materials_version"] == 2


def test_llm_test_route_uses_mock_provider(client, monkeypatch):
    _user(client, "llm-route@example.com")
    saved = client.put(
        "/api/integrations/llm",
        json={"config": {"provider": "openai_compat", "api_key": "compat-secret-key", "model": "local", "base_url": "https://1.1.1.1/v1"}},
    )
    assert saved.status_code == 200, saved.text
    calls = {"n": 0}

    class FakeResponse:
        status_code = 200

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers=None):
            calls["n"] += 1
            assert url.endswith("/models")
            assert "compat-secret-key" not in url
            return FakeResponse()

    monkeypatch.setattr("app.routers.integrations.get_settings_force_mock", lambda: False)
    monkeypatch.setattr("app.ssrf.validate_public_url", lambda url, allowed_schemes=("https",): url)
    monkeypatch.setattr("httpx.Client", FakeClient)
    tested = client.post("/api/integrations/llm/test")
    assert tested.status_code == 200, tested.text
    assert tested.json()["mode"] == "live"
    assert calls["n"] == 1
    assert "compat-secret-key" not in tested.text


def test_llm_test_blocks_private_custom_url(client, monkeypatch):
    _user(client, "llm-ssrf@example.com")
    saved = client.put(
        "/api/integrations/llm",
        json={"config": {"provider": "openai_compat", "api_key": "compat-secret-key", "model": "local", "base_url": "https://1.1.1.1/v1"}},
    )
    assert saved.status_code == 200, saved.text
    from app.db import SessionLocal
    from app.models import User, UserIntegration
    from app.services.integrations import load_config, save_integration

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "llm-ssrf@example.com").one()
        row = db.query(UserIntegration).filter(UserIntegration.user_id == user.id, UserIntegration.provider == "llm").one()
        config = load_config(row)
        config["base_url"] = "https://127.0.0.1/v1"
        save_integration(db, user.id, "llm", config)
        db.commit()
    finally:
        db.close()
    monkeypatch.setattr("app.routers.integrations.get_settings_force_mock", lambda: False)
    tested = client.post("/api/integrations/llm/test")
    assert tested.status_code == 400
    assert "public HTTPS" in tested.json()["detail"]


def test_automation_preview_and_board_controls(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "board-admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _user(client, "board-admin@example.com")
    preview = client.post(
        "/api/preferences/dry-run",
        json={"review_mode": "auto", "auto_submit_threshold": 85, "review_floor": 70},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["saved"] is False
    summary = client.get("/api/preferences/automation")
    assert summary.status_code == 200
    assert "auto_submitted" in summary.json()
    boards = client.get("/api/admin/boards")
    assert boards.status_code == 200, boards.text
    updated = client.put("/api/admin/boards/greenhouse", json={"disabled": True, "max_per_hour": 2, "max_per_day": 4})
    assert updated.status_code == 200, updated.text
    assert updated.json()["disabled"] is True
    checked = client.post("/api/admin/boards/health-check")
    assert checked.status_code == 200, checked.text
    assert checked.json()["boards"]
    assert all(row["mode"] == "mock" for row in checked.json()["boards"])
    analytics = client.get("/api/analytics?source=greenhouse&rule=review")
    assert analytics.status_code == 200
    assert "rate_trend" in analytics.json()
    get_settings.cache_clear()


def test_user_cannot_change_board_policy(client):
    _user(client, "plain-board@example.com")
    denied = client.put("/api/admin/boards/greenhouse", json={"disabled": True})
    assert denied.status_code == 403


def test_vault_rotate_verifies_and_hides_secret(client):
    _user(client, "vault-rotate@example.com")
    saved = client.put("/api/integrations/jooble", json={"config": {"api_key": "old-secret-1111"}})
    assert saved.status_code == 200, saved.text
    rotated = client.post(
        "/api/vault/rotate",
        json={"kind": "integration", "provider": "jooble", "secret": "new-secret-2222", "field": "api_key"},
    )
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["verified"] is True
    assert "new-secret-2222" not in rotated.text
    assert "old-secret-1111" not in client.get("/api/vault/status").text
    status = client.get("/api/vault/status").json()
    assert status["rotate_after_days"] == 90
    assert any(item["provider"] == "jooble" and item.get("key_version") for item in status["items"])
