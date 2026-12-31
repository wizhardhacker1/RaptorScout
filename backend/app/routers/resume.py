from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import Resume, ResumeVersion, User
from app.sanitize import sanitize_html, sanitize_text
from app.schemas import ResumeIn
from app.services.pdf import generate_resume_pdf
from app.services.tailor import resume_to_dict
from app.services.versions import create_version, referenced, version_diff

router = APIRouter(prefix="/resume", tags=["resume"])


def _serialize(resume: Resume) -> dict:
    return {
        "headline": resume.headline,
        "summary_html": resume.summary_html,
        "location": resume.location,
        "email": resume.email,
        "phone": resume.phone,
        "website": resume.website,
        "experience": resume.experience or [],
        "education": resume.education or [],
        "skills": resume.skills or [],
        "metrics": resume.metrics or [],
        "behavioral_qa": resume.behavioral_qa or [],
        "current_version_id": resume.current_version_id,
    }


def _apply(resume: Resume, payload: ResumeIn) -> None:
    resume.headline = sanitize_text(payload.headline, 300)
    resume.summary_html = sanitize_html(payload.summary_html)
    resume.location = sanitize_text(payload.location, 200)
    resume.email = sanitize_text(payload.email, 320)
    resume.phone = sanitize_text(payload.phone, 40)
    resume.website = sanitize_text(payload.website, 300)
    resume.experience = payload.experience
    resume.education = payload.education
    resume.skills = [sanitize_text(s, 80) for s in payload.skills]
    resume.metrics = [sanitize_text(m, 300) for m in payload.metrics]
    resume.behavioral_qa = payload.behavioral_qa


@router.get("")
def get_resume(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return _serialize(resume)


@router.put("")
def put_resume(
    payload: ResumeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        resume = Resume(user_id=user.id)
        db.add(resume)
        db.flush()
    _apply(resume, payload)
    version = create_version(db, user, resume, payload.change_note or "Saved master resume")
    db.commit()
    body = _serialize(resume)
    body["version_number"] = version.version_number
    return body


@router.get("/versions")
def list_versions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.user_id == user.id)
        .order_by(ResumeVersion.version_number.desc())
        .all()
    )
    return [
        {
            "id": row.id,
            "version_number": row.version_number,
            "change_note": row.change_note,
            "archived": row.archived,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "referenced": referenced(db, row.id),
        }
        for row in rows
    ]


@router.get("/versions/{version_id}/diff")
def diff_version(version_id: str, against: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(ResumeVersion, version_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    other = None
    if against:
        other = db.get(ResumeVersion, against)
    else:
        other = (
            db.query(ResumeVersion)
            .filter(ResumeVersion.user_id == user.id, ResumeVersion.version_number < row.version_number)
            .order_by(ResumeVersion.version_number.desc())
            .first()
        )
    if other and other.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    before = other.snapshot if other else {}
    return {"from": other.version_number if other else None, "to": row.version_number, "changes": version_diff(before, row.snapshot or {})}


@router.post("/versions/{version_id}/restore")
def restore_version(
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(ResumeVersion, version_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    snap = row.snapshot or {}
    resume.headline = snap.get("headline") or ""
    resume.summary_html = snap.get("summary_html") or ""
    resume.location = snap.get("location") or ""
    resume.email = snap.get("email") or ""
    resume.phone = snap.get("phone") or ""
    resume.website = snap.get("website") or ""
    resume.experience = snap.get("experience") or []
    resume.education = snap.get("education") or []
    resume.skills = snap.get("skills") or []
    resume.metrics = snap.get("metrics") or []
    resume.behavioral_qa = snap.get("behavioral_qa") or []
    created = create_version(db, user, resume, f"Restored from version {row.version_number}")
    db.commit()
    return {"id": created.id, "version_number": created.version_number, "restored_from": row.version_number}


@router.delete("/versions/{version_id}")
def delete_version(
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(ResumeVersion, version_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    if referenced(db, row.id):
        row.archived = True
        db.commit()
        return {"deleted": False, "archived": True, "reason": "version is referenced by applications"}
    db.delete(row)
    db.commit()
    return {"deleted": True, "archived": False}


@router.get("/pdf")
def resume_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    pdf = generate_resume_pdf(resume_to_dict(resume, user))
    return Response(content=pdf, media_type="application/pdf")
