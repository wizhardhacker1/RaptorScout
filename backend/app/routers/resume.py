from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import Resume, User
from app.sanitize import sanitize_html, sanitize_text
from app.schemas import ResumeIn
from app.services.pdf import generate_resume_pdf
from app.services.tailor import resume_to_dict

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
    }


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
    db.commit()
    return _serialize(resume)


@router.get("/pdf")
def resume_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    pdf = generate_resume_pdf(resume_to_dict(resume, user))
    return Response(content=pdf, media_type="application/pdf")
