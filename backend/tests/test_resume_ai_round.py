import io
from pathlib import Path

import pyotp
from pypdf import PdfReader

from tests.conftest import refresh_csrf
from tests.make_resume_pdf import PAGE_ONE, PAGE_TWO, write_resume_pdf

PASSWORD = "CorrectHorseBattery1"
PDF = Path(__file__).resolve().parent / "fixtures" / "realistic_resume.pdf"

REQUIRED = [
    "Northline Health",
    "Built the daily intake board used by 14 coordinators.",
    "Led the Friday staffing huddle for two clinic sites.",
    "Brightpath Clinics",
    "Coordinated interpreter requests for Spanish visits.",
    "State University",
    "Certified Medical Assistant",
    "Clinic intake dashboard",
    "Added a missing-consent flag for the morning huddle.",
    "scheduling",
]


def _user(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Jordan Hale"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def test_realistic_resume_fills_builder_and_materials(client):
    write_resume_pdf(PDF)
    _user(client, "resume-ai@example.com")
    uploaded = client.post(
        "/api/onboarding/resume-upload",
        files={"file": ("realistic_resume.pdf", io.BytesIO(PDF.read_bytes()), "application/pdf")},
    )
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["builder_updated"] is True
    resume = client.get("/api/resume").json()
    blob = " ".join(
        [
            resume.get("summary_html") or "",
            " ".join(resume.get("skills") or []),
            " ".join(resume.get("certifications") or []),
            " ".join(
                f"{item.get('company', '')} {' '.join(item.get('bullets') or [])}"
                for item in resume.get("experience") or []
            ),
            " ".join(item.get("school") or "" for item in resume.get("education") or []),
            " ".join(
                f"{item.get('name', '')} {' '.join(item.get('bullets') or [])}"
                for item in resume.get("projects") or []
            ),
        ]
    )
    for fact in REQUIRED:
        assert fact in blob, fact

    improved = client.post("/api/resume/improve")
    assert improved.status_code == 200, improved.text
    body = improved.json()
    assert body["critique"]
    assert body["proposals"]
    assert any(item["proposed"] != item["original"] or item.get("flag") for item in body["proposals"])

    from app.db import SessionLocal
    from app.models import Application, Job, User
    from app.services.pdf import render_resume_html
    from app.services.pipeline import store_materials
    from app.services.tailor import merge_resume_sources

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "resume-ai@example.com").one()
        resume_row = user.resume
        merged, _label = merge_resume_sources(resume_row, user)
        job = Job(source="fixture", external_id="full-1", company="Aether", title="Operations Lead", description="scheduling intake", url="https://example.com/j")
        db.add(job)
        db.flush()
        app = Application(user_id=user.id, job_id=job.id, status="queued", match_score=80)
        db.add(app)
        db.flush()
        assert store_materials(db, user, app, job, merged)
        db.commit()
        html = render_resume_html(app.tailored_resume or {}, {"title": job.title, "company": job.company})
        from app.services.storage import get_pdf

        pdf_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(get_pdf(app.pdf_object_key))).pages)
    finally:
        db.close()
    for fact in REQUIRED:
        assert fact in html, fact
        assert fact in pdf_text, fact
    assert PAGE_ONE.splitlines()[0] in pdf_text or "Jordan Hale" in pdf_text
    assert "Projects" in html
    assert PAGE_TWO.splitlines()[1] in html or "Clinic intake dashboard" in html


def test_live_provider_http_is_used_when_configured(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER_HTTP_MOCK", "1")
    calls = []

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": '{"summary":"Clinic operations lead.","experience":[],"skills":[],"education":[],"certifications":[],"projects":[]}'}}]}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, headers=None):
            calls.append(url)
            return FakeResponse()

    monkeypatch.setattr("app.llm.provider.httpx.Client", FakeClient)
    monkeypatch.setattr("app.llm.provider.validate_public_url", lambda *args, **kwargs: None)
    _user(client, "live-ai@example.com")
    saved = client.put("/api/integrations/llm", json={"config": {"provider": "xai", "model": "grok-4-1-fast-non-reasoning", "api_key": "test-key-1234"}})
    assert saved.status_code == 200, saved.text
    from app.db import SessionLocal
    from app.llm.provider import provider_for_user
    from app.models import User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "live-ai@example.com").one()
        provider = provider_for_user(db, user.id)
        assert provider.name != "mock"
        provider.complete("Parse this resume into structured JSON.\nRESUME_TEXT:\nClinic")
    finally:
        db.close()
    assert calls
    assert calls[0].endswith("/chat/completions")
