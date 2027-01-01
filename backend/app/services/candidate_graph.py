"""Unified candidate graph built from resume, preferences, and assessment."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Resume, User
from app.services.career_profiles import keyword_suggestions, resume_blob
from app.services.resume_parse import profile_from_text
from app.services.skill_suggest import suggest_skills

PARSER_VERSION = 2


def _merge_experience(current: list[dict], parsed: list[dict]) -> list[dict]:
    if not current:
        return list(parsed)
    merged = []
    for item in current:
        row = dict(item)
        match = next(
            (
                candidate
                for candidate in parsed
                if (row.get("title") and row.get("title") == candidate.get("title"))
                or (row.get("company") and row.get("company") == candidate.get("company"))
            ),
            None,
        )
        if match:
            for key in ("title", "company", "location", "dates"):
                if not row.get(key) and match.get(key):
                    row[key] = match[key]
            if not row.get("bullets") and match.get("bullets"):
                row["bullets"] = match["bullets"]
        merged.append(row)
    return merged


def reparse_stored_resume(resume: Resume) -> bool:
    text = resume.uploaded_text or ""
    if not text:
        return False
    parsed = profile_from_text(text)
    resume.uploaded_profile = parsed
    resume.experience = _merge_experience(list(resume.experience or []), list(parsed.get("experience") or []))
    if not resume.education and parsed.get("education"):
        resume.education = parsed["education"]
    if not resume.skills and parsed.get("skills"):
        resume.skills = parsed["skills"]
    if not resume.certifications and parsed.get("certifications"):
        resume.certifications = parsed["certifications"]
    if not resume.projects and parsed.get("projects"):
        resume.projects = parsed["projects"]
    if not resume.location and parsed.get("location"):
        resume.location = parsed["location"]
    resume.parser_version = PARSER_VERSION
    return True


def build_graph(user: User, resume: Resume) -> dict[str, Any]:
    prefs = user.preferences
    experience = resume.experience or []
    graph = {
        "skills": list(resume.skills or []),
        "suggested_skills": list(resume.suggested_skills or []),
        "titles": [item.get("title") for item in experience if item.get("title")],
        "companies": [item.get("company") for item in experience if item.get("company")],
        "dates": [item.get("dates") for item in experience if item.get("dates")],
        "education": resume.education or [],
        "certifications": resume.certifications or [],
        "profiles": [item.get("title") for item in ((prefs.target_roles if prefs else None) or []) if isinstance(item, dict) and item.get("title")] or list((prefs.career_profiles if prefs else None) or []),
        "suggested_profiles": keyword_suggestions(
            resume_blob(
                {
                    "headline": resume.headline,
                    "summary_html": resume.summary_html,
                    "skills": resume.skills or [],
                    "experience": experience,
                    "education": resume.education or [],
                    "certifications": resume.certifications or [],
                    "behavioral_profile": resume.behavioral_profile or {},
                }
            )
        ),
        "location": {
            "label": (prefs.location_label if prefs else "") or resume.location or "",
            "city": prefs.location_city if prefs else "",
            "state": prefs.location_state if prefs else "",
            "zip": prefs.location_zip if prefs else "",
        },
        "work_settings": list((prefs.work_settings if prefs else None) or []),
        "behavioral_strengths": list((resume.behavioral_profile or {}).get("strengths") or []),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "parser_version": resume.parser_version or 0,
    }
    resume.candidate_graph = graph
    return graph


def refresh_candidate(db: Session, user: User, provider=None, *, reparse: bool = False) -> dict[str, Any]:
    resume = user.resume or db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        return {}
    if reparse or (resume.uploaded_text and (resume.parser_version or 0) < PARSER_VERSION):
        reparse_stored_resume(resume)
    evidence = {
        "skills": resume.skills or [],
        "experience": resume.experience or [],
        "projects": resume.projects or [],
    }
    if provider is not None:
        resume.suggested_skills = suggest_skills(resume.uploaded_text or "", evidence, provider)
    else:
        from app.services.skill_suggest import _heuristic, _evidence_text

        resume.suggested_skills = _heuristic(_evidence_text(resume.uploaded_text or "", evidence), list(resume.skills or []))
    return build_graph(user, resume)


def backfill_candidate_graphs(db: Session) -> int:
    updated = 0
    rows = db.query(Resume).filter(Resume.parser_version < PARSER_VERSION).all()
    for resume in rows:
        user = resume.user
        if not user:
            continue
        refresh_candidate(db, user, None, reparse=bool(resume.uploaded_text))
        updated += 1
    if updated:
        db.commit()
    return updated
