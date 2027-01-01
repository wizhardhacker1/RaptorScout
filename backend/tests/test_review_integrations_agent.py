import hashlib
import hmac
import json
import time
from pathlib import Path

import pyotp

from app.services.alerts import parse_alert_email
from app.services.dedupe import canonical_key
from app.services.matching import score_job_detailed
from app.services.review import decide_route, quality_checks
from app.sources.boards import RemotiveSource
from app.sources.http import assert_allowed
from app.ssrf import SSRFError
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _user(client, email="rev@example.com"):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Rev User"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    client.put(
        "/api/resume",
        json={
            "headline": "Senior Software Engineer",
            "summary_html": "<p>Ships systems.</p>",
            "location": "Remote",
            "email": email,
            "phone": "555-0100",
            "website": "",
            "experience": [{"title": "Senior Software Engineer", "company": "Orbit", "dates": "2020-2026", "bullets": ["APIs"]}],
            "education": [],
            "skills": ["python", "fastapi", "postgresql", "typescript", "docker", "aws"],
            "metrics": [],
            "behavioral_qa": [{"q": "Tell me about yourself", "a": "Builder."}],
        },
    )
    refresh_csrf(client)
    client.put(
        "/api/preferences",
        json={
            "target_titles": ["Senior Software Engineer"],
            "remote_only": True,
            "locations": [],
            "min_salary": 150000,
            "company_blacklist": ["Blacklisted Corp"],
            "match_threshold": 85,
            "daily_apply_cap": 10,
            "greenhouse_boards": [],
            "lever_companies": [],
            "ashby_boards": [],
            "auto_apply": False,
            "review_mode": "auto",
            "auto_submit_threshold": 85,
            "review_floor": 70,
        },
    )
    refresh_csrf(client)


def test_match_breakdown_and_blacklist():
    resume = {"skills": ["python", "rust"]}
    prefs = {"target_titles": ["Senior Software Engineer"], "remote_only": True, "locations": [], "min_salary": 100000, "company_blacklist": ["Nope"]}
    job = {"title": "Senior Software Engineer", "company": "Acme", "location": "Remote", "remote": True, "salary_max": 150000, "description": "python"}
    score, _expl, breakdown = score_job_detailed(resume, prefs, job)
    assert score > 0
    assert breakdown["matched_skills"] == ["python"]
    assert "rust" in breakdown["missing_skills"]
    blocked = score_job_detailed(resume, prefs, {**job, "company": "Nope"})[2]
    assert blocked["blocked"] is True


def test_review_routes():
    assert decide_route(mode="auto", score=90, threshold=85, review_floor=70, failures=[], manual=False)[0] == "auto"
    assert decide_route(mode="auto", score=75, threshold=85, review_floor=70, failures=[], manual=False)[0] == "review"
    assert decide_route(mode="auto", score=90, threshold=85, review_floor=70, failures=["bad"], manual=False)[0] == "review"
    assert decide_route(mode="auto", score=99, threshold=85, review_floor=70, failures=[], manual=True)[0] == "review"
    assert decide_route(mode="always", score=99, threshold=85, review_floor=70, failures=[], manual=False)[0] == "review"
    assert decide_route(mode="never", score=99, threshold=85, review_floor=70, failures=[], manual=False)[0] == "hold"
    fails = quality_checks(
        {"headline": "Eng", "experience": [{"company": "Orbit", "dates": "2020"}], "behavioral_qa": []},
        {"headline": "Eng", "summary_html": "<p>Hi</p>", "skills": ["python"], "experience": [{"company": "FakeCo", "dates": "1999"}]},
        {"required_questions": ["Why us?"]},
    )
    assert any("hallucinated employer" in f for f in fails)
    assert any("unanswered" in f for f in fails)


def test_auto_approve_discovery_and_review_edit(client):
    _user(client)
    disc = client.post("/api/jobs/discover")
    assert disc.status_code == 200, disc.text
    apps = client.get("/api/applications").json()
    match = [a for a in apps if a["job"]["company"] == "Aether Propulsion" and a["job"]["source"] == "fixture"][0]
    assert match["status"] == "applied"
    assert match["approved_pdf_sha256"]
    assert match["approved_pdf_sha256"] == match["pdf_sha256"]
    detail = client.get(f"/api/applications/{match['id']}/review")
    assert detail.status_code == 200
    assert detail.json()["match_breakdown"]["rules"]


def test_review_everything_and_reject(client):
    _user(client, "always@example.com")
    client.put(
        "/api/preferences",
        json={
            "target_titles": ["Senior Software Engineer"],
            "remote_only": True,
            "min_salary": 150000,
            "company_blacklist": ["Blacklisted Corp"],
            "match_threshold": 85,
            "daily_apply_cap": 10,
            "review_mode": "always",
            "auto_submit_threshold": 85,
            "review_floor": 70,
        },
    )
    refresh_csrf(client)
    client.post("/api/jobs/discover")
    apps = client.get("/api/applications").json()
    match = [a for a in apps if a["job"]["company"] == "Aether Propulsion" and a["job"]["source"] == "fixture"][0]
    assert match["status"] == "action_required"
    rejected = client.post(f"/api/applications/{match['id']}/review/reject")
    assert rejected.json()["status"] == "rejected"


def test_integrations_never_echo_and_watchlist(client):
    _user(client, "keys@example.com")
    saved = client.put("/api/integrations/adzuna", json={"config": {"app_id": "abcd1234", "app_key": "secret-key-9999"}})
    assert saved.status_code == 200, saved.text
    assert "secret-key-9999" not in saved.text
    assert saved.json()["last4"] == "9999"
    listed = client.get("/api/integrations")
    assert "secret-key-9999" not in listed.text
    tested = client.post("/api/integrations/adzuna/test")
    assert tested.json()["mode"] == "fixture"
    missing = client.put("/api/integrations/smtp", json={"config": {"host": "smtp.example.com"}})
    assert missing.status_code == 400
    llm = client.put("/api/integrations/llm", json={"config": {"provider": "xai", "api_key": "xai-secret-key-4242", "model": "grok-4-1-fast-non-reasoning"}})
    assert llm.status_code == 200, llm.text
    assert "xai-secret-key-4242" not in llm.text
    llm_test = client.post("/api/integrations/llm/test")
    assert llm_test.status_code == 200, llm_test.text
    assert llm_test.json()["mode"] == "fixture"
    assert "tokens" in llm_test.json()["detail"]
    assert "xai-secret-key-4242" not in client.get("/api/integrations").text
    smtp = client.put(
        "/api/integrations/smtp",
        json={"config": {"host": "smtp.example.com", "port": "587", "security": "starttls", "from_addr": "jobs@example.com"}},
    )
    assert smtp.status_code == 200, smtp.text
    assert "password" not in smtp.text
    bad = client.post("/api/watchlist", json={"source": "greenhouse", "slug": "../etc"})
    assert bad.status_code == 400
    ok = client.post("/api/watchlist", json={"source": "greenhouse", "slug": "aether"})
    assert ok.status_code == 200
    health = client.get("/api/sources/health")
    assert health.status_code == 200
    vault = client.get("/api/vault/status")
    assert vault.json()["mfa_enabled"] is True
    assert "secret-key-9999" not in vault.text


def test_allowlist_blocks_wrong_host():
    try:
        assert_allowed("https://example.com/jobs", ["api.adzuna.com"])
        raised = False
    except SSRFError:
        raised = True
    assert raised


def test_fixture_adapter_and_dedupe():
    jobs = RemotiveSource().fetch({})
    assert jobs and jobs[0].company == "Northline Systems"
    assert canonical_key("Acme", "Engineer", "Remote", "https://Example.com/jobs/1/") == canonical_key(
        "Other", "Role", "NYC", "https://example.com/jobs/1"
    )


def test_alert_parser_and_bookmark(client):
    body = (Path(__file__).resolve().parents[2] / "fixtures" / "alerts" / "linkedin.txt").read_text()
    jobs = parse_alert_email("jobs-noreply@linkedin.com", "Job alert: Senior Software Engineer", body)
    assert jobs
    assert jobs[0]["ats_url"].startswith("https://boards.greenhouse.io/")
    _user(client, "mark@example.com")
    token = client.post("/api/bookmark/token").json()["token"]
    saved = client.post("/api/bookmark/save", json={"token": token, "url": "https://8.8.8.8/jobs/1", "title": "Engineer"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["scraped"] is False
    again = client.post("/api/bookmark/save", json={"token": token, "url": "https://8.8.8.8/jobs/1", "title": "Engineer"})
    assert again.status_code == 401


def _sign(secret: str, ts: str, body: bytes) -> str:
    digest = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return "sha256=" + digest


def test_agent_hmac_replay_and_cap(client, monkeypatch):
    denied = client.post("/api/agent-tokens", json={"name": "bot", "expires_days": 7})
    assert denied.status_code in {401, 403}
    monkeypatch.setenv("ADMIN_EMAILS", "agent-admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _user(client, "agent-admin@example.com")
    created = client.post("/api/admin/agents", json={"name": "bot"})
    assert created.status_code == 200, created.text
    token = created.json()["token"]
    agent_id = created.json()["token_id"]
    assert token not in client.get("/api/admin/agents").text
    client.post("/api/jobs/discover")
    ts = str(int(time.time() * 1000))
    headers = {
        "x-rs-agent-id": agent_id,
        "x-rs-timestamp": ts,
        "x-rs-signature": _sign(token, ts, b""),
    }
    nxt = client.get("/api/agent/next", headers=headers)
    assert nxt.status_code == 200, nxt.text
    replay = client.get("/api/agent/next", headers=headers)
    assert replay.status_code == 401
    bad = client.post("/api/agent/heartbeat", headers={**headers, "x-rs-signature": "sha256=00"}, content=b"")
    assert bad.status_code == 401
