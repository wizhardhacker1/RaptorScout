from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf, require_mfa
from app.models import Application, Resume, User
from app.services.pdf import generate_resume_pdf
from app.services.pipeline import (
    applications_today,
    approve_application,
    materials_are_stale,
    store_materials,
    tailor_and_store,
)
from app.services.review import pdf_hash
from app.services.storage import get_pdf, object_key_for, put_pdf
from app.services.tailor import merge_resume_sources, resume_to_dict

router = APIRouter(prefix="/applications", tags=["review"])


class ReviewEditIn(BaseModel):
    tailored_resume: dict | None = None
    cover_letter: str | None = None
    qa_answers: list | None = None


class BulkIn(BaseModel):
    application_ids: list[str]


def _owned(db: Session, user: User, application_id: str) -> Application:
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    return app


@router.get("/{application_id}/review")
def review_detail(application_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = _owned(db, user, application_id)
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    master = resume_to_dict(resume, user) if resume else {}
    source_label = ""
    if resume:
        merged, source_label = merge_resume_sources(resume, user)
        master = merged
        if materials_are_stale(app, resume) or not (app.tailored_resume or {}).get("experience"):
            store_materials(db, user, app, app.job, merged)
            db.commit()
            db.refresh(app)
    tailored = app.tailored_resume or {}
    return {
        "id": app.id,
        "status": app.status,
        "match_score": app.match_score,
        "match_breakdown": app.match_breakdown or {},
        "match_explanation": app.match_explanation or [],
        "master_resume": master,
        "resume_source": source_label or (app.tailored_resume or {}).get("resume_source") or "",
        "account_name": user.full_name,
        "account_email": user.email,
        "tailored_resume": tailored if resume else (app.tailored_resume or {}),
        "generated_from": {
            "version_number": (app.tailored_resume or {}).get("master_version_number"),
            "version_id": (app.tailored_resume or {}).get("master_version_id") or "",
            "generated_at": (app.tailored_resume or {}).get("generated_at") or "",
        },
        "can_regenerate": app.status in {"queued", "action_required", "needs_login"},
        "cover_letter": app.cover_letter,
        "qa_answers": app.qa_answers or [],
        "pdf_sha256": app.pdf_sha256,
        "approved_pdf_sha256": app.approved_pdf_sha256,
        "quality_notes": app.quality_notes,
        "action_reason": app.action_reason,
        "job": {"title": app.job.title, "company": app.job.company, "source": app.job.source},
    }


@router.post("/{application_id}/review/edit")
def edit_review(
    application_id: str,
    payload: ReviewEditIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = _owned(db, user, application_id)
    if payload.tailored_resume is not None:
        app.tailored_resume = payload.tailored_resume
    if payload.cover_letter is not None:
        app.cover_letter = payload.cover_letter
    if payload.qa_answers is not None:
        app.qa_answers = payload.qa_answers
    materials = dict(app.tailored_resume or {})
    materials["cover_letter"] = app.cover_letter or materials.get("cover_letter") or ""
    pdf = generate_resume_pdf(materials, {"title": app.job.title, "company": app.job.company})
    put_pdf(object_key_for(user.id, app.id), pdf)
    app.pdf_object_key = object_key_for(user.id, app.id)
    app.pdf_sha256 = pdf_hash(pdf)
    app.approved_pdf_sha256 = ""
    app.approved_at = None
    app.status = "action_required"
    app.action_reason = "quality_review"
    db.commit()
    return {"id": app.id, "pdf_sha256": app.pdf_sha256}


@router.post("/{application_id}/review/regenerate")
def regenerate(
    application_id: str,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = _owned(db, user, application_id)
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    merged, _label = merge_resume_sources(resume, user)
    tailor_and_store(db, user, app, app.job, merged)
    db.commit()
    return {"id": app.id, "status": app.status, "pdf_sha256": app.pdf_sha256}


@router.post("/{application_id}/review/approve")
def approve_review(
    application_id: str,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = _owned(db, user, application_id)
    app = approve_application(db, user, app, reason="user approved")
    return {"id": app.id, "status": app.status, "approved_pdf_sha256": app.approved_pdf_sha256}


@router.post("/{application_id}/review/reject")
def reject_review(
    application_id: str,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = _owned(db, user, application_id)
    app.status = "rejected"
    app.action_reason = "rejected_by_user"
    app.approved_pdf_sha256 = ""
    db.commit()
    return {"id": app.id, "status": app.status}


@router.post("/review/bulk-approve")
def bulk_approve(
    payload: BulkIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    prefs = user.preferences
    cap = prefs.daily_apply_cap if prefs else 10
    done = []
    for application_id in payload.application_ids:
        if applications_today(db, user.id) >= cap:
            break
        app = db.get(Application, application_id)
        if not app or app.user_id != user.id:
            continue
        approve_application(db, user, app, reason="bulk approved")
        done.append(application_id)
    return {"approved": done, "daily_cap": cap}
