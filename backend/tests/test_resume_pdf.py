from pathlib import Path

from app.services.matching import score_job
from app.services.resume_parse import (
    ResumeParseError,
    education_from_text,
    parse_resume_bytes,
    parse_resume_isolated,
    skills_from_text,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_resume.pdf"


def test_compressed_pdf_extracts_text_skills_and_associate_degree():
    data = FIXTURE.read_bytes()
    text = parse_resume_bytes("resume.pdf", data)
    assert "Alex Rivera" in text
    assert "Python" in text
    assert "%PDF" not in text
    skills = skills_from_text(text)
    assert "Python" in skills
    assert education_from_text(text)[0]["degree"] == "Associate's degree"
    isolated = parse_resume_isolated("resume.pdf", data)
    assert "FastAPI" in isolated
    _score, explanation = score_job(
        {"skills": skills, "headline": "Alex Rivera"},
        {"remote_only": False, "locations": [], "target_titles": ["Python engineer"]},
        {"title": "Python engineer", "description": "Python FastAPI SQL", "location": "Remote", "remote": True},
    )
    assert "Resume has no skills listed." not in explanation


def test_pdf_without_text_is_rejected():
    try:
        parse_resume_bytes("scan.pdf", b"%PDF-1.4\n1 0 obj<< /Type /Catalog >>\nendobj\n%%EOF")
        raised = False
    except ResumeParseError as exc:
        raised = True
        assert "text" in str(exc).lower() or "read" in str(exc).lower()
    assert raised
