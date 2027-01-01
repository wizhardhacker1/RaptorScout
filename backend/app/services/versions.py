from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import Application, Resume, ResumeVersion, User


def snapshot_resume(resume: Resume, user: User) -> dict[str, Any]:
    return {
        "full_name": user.full_name,
        "headline": resume.headline,
        "summary_html": resume.summary_html,
        "location": resume.location,
        "email": resume.email or user.email,
        "phone": resume.phone or user.phone,
        "website": resume.website,
        "experience": resume.experience or [],
        "education": resume.education or [],
        "skills": resume.skills or [],
        "metrics": resume.metrics or [],
        "certifications": getattr(resume, "certifications", None) or [],
        "projects": getattr(resume, "projects", None) or [],
        "behavioral_qa": resume.behavioral_qa or [],
        "behavioral_profile": getattr(resume, "behavioral_profile", None) or {},
    }


def create_version(db: Session, user: User, resume: Resume, change_note: str) -> ResumeVersion:
    last = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.user_id == user.id)
        .order_by(ResumeVersion.version_number.desc())
        .first()
    )
    number = (last.version_number if last else 0) + 1
    row = ResumeVersion(
        user_id=user.id,
        version_number=number,
        snapshot=snapshot_resume(resume, user),
        change_note=(change_note or "Saved master resume")[:300],
    )
    db.add(row)
    db.flush()
    resume.current_version_id = row.id
    return row


def version_diff(left: dict[str, Any], right: dict[str, Any]) -> list[dict[str, Any]]:
    keys = sorted(set(left) | set(right))
    changes = []
    for key in keys:
        if left.get(key) != right.get(key):
            changes.append({"field": key, "before": left.get(key), "after": right.get(key)})
    return changes


def referenced(db: Session, version_id: str) -> bool:
    return db.query(Application).filter(Application.master_version_id == version_id).first() is not None
