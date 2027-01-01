from pathlib import Path

import pytest

from app.services.pdf import render_resume_html
from app.ssrf import SSRFError, validate_llm_url, validate_public_url


def test_empty_resume_sections_are_omitted():
    html = render_resume_html(
        {
            "full_name": "Jordan Hale",
            "headline": "Clinic Operations Lead",
            "summary_html": "<p>Clinic operations lead.</p>",
            "skills": ["scheduling"],
            "experience": [{"title": "Clinic Operations Lead", "company": "Northline Health", "dates": "Jan 2021 - Present", "bullets": ["Built the daily intake board."]}],
            "education": [{"school": "State University", "degree": "Bachelor's degree", "dates": "2018"}],
            "projects": [],
            "certifications": [],
            "metrics": [],
            "cover_letter": "",
        }
    )
    assert "Selected results" not in html
    assert "Projects" not in html
    assert "Certifications" not in html
    assert "None listed." not in html
    assert "No cover letter text was generated." not in html
    assert "Experience" in html
    assert "Northline Health" in html


def test_llm_allowlist_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("LLM_TEST_ALLOWLIST", raising=False)
    with pytest.raises(SSRFError):
        validate_llm_url("http://127.0.0.1:8080/v1")
    with pytest.raises(SSRFError):
        validate_public_url("http://localhost:8080/v1")


def test_llm_allowlist_permits_only_named_test_host(monkeypatch):
    monkeypatch.setenv("LLM_TEST_ALLOWLIST", "127.0.0.1")
    assert validate_llm_url("http://127.0.0.1:8080/v1/chat/completions")
    with pytest.raises(SSRFError):
        validate_llm_url("http://localhost:8080/v1")


def test_production_compose_does_not_enable_llm_test_allowlist():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    example = (root / ".env.example").read_text(encoding="utf-8")
    assert "LLM_TEST_ALLOWLIST" not in compose
    assert "LLM_TEST_ALLOWLIST" not in example
