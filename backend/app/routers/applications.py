from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf, require_mfa
from app.models import Application, User
from app.schemas import StatusUpdateIn
from app.services.billing import create_invoice, get_settings_row, invoice_payload, user_accepted
from app.services.outcomes import InvalidTransition, history, record_status
from app.services.pipeline import approve_application as approve_and_submit
from app.services.resolve import apply_label, source_label
from app.services.storage import get_pdf, presign_get

router = APIRouter(prefix="/applications", tags=["applications"])

_HIRED_HITS: dict[str, list[float]] = {}


def _limit_hired(user_id: str) -> None:
    import time

    now = time.time()
    hits = [stamp for stamp in _HIRED_HITS.get(user_id, []) if now - stamp < 3600]
    if len(hits) >= 5:
        _HIRED_HITS[user_id] = hits
        raise HTTPException(status_code=429, detail="Too many hired updates. Try again later.")
    hits.append(now)
    _HIRED_HITS[user_id] = hits


def _serialize(app: Application, probability: dict | None = None) -> dict:
    job = app.job
    payload = {
        "id": app.id,
        "status": app.status,
        "match_score": app.match_score,
        "match_explanation": app.match_explanation or [],
        "match_breakdown": app.match_breakdown or {},
        "matched_profile": (app.match_breakdown or {}).get("matched_role") or (app.match_breakdown or {}).get("matched_profile") or "",
        "matched_role": (app.match_breakdown or {}).get("matched_role") or (app.match_breakdown or {}).get("matched_profile") or "",
        "skip_reason": app.skip_reason,
        "pdf_sha256": app.pdf_sha256,
        "master_version_id": app.master_version_id,
        "approved_pdf_sha256": app.approved_pdf_sha256,
        "cover_letter": app.cover_letter,
        "action_reason": app.action_reason,
        "quality_notes": app.quality_notes,
        "pdf_object_key": app.pdf_object_key,
        "interview_prep": app.interview_prep or {},
        "submitted_at": app.submitted_at.isoformat() if app.submitted_at else None,
        "created_at": app.created_at.isoformat() if app.created_at else None,
        "interview_probability": probability or {},
        "applied_by_agent": app.applied_by_agent or "",
        "job": {
            "id": job.id,
            "source": job.source,
            "company": job.company,
            "title": job.title,
            "location": job.location,
            "url": job.url,
            "apply_url": job.resolved_apply_url or job.apply_url,
            "resolved_apply_url": job.resolved_apply_url or "",
            "ats_type": job.ats_type or "",
            "apply_label": apply_label(job.ats_type or ""),
            "source_label": source_label(job.source or ""),
            "listing_url": job.url or "",
            "attribution": job.attribution or "",
        },
    }
    return payload


def _probability_for(db: Session, user: User, app: Application) -> dict:
    from app.models import Resume
    from app.services.probability import interview_probability
    from app.services.tailor import resume_to_dict

    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    resume_data = resume_to_dict(resume, user) if resume else {}
    history = [
        {"source": row.job.source, "title": row.job.title, "status": row.status}
        for row in db.query(Application).filter(Application.user_id == user.id, Application.id != app.id).all()
        if row.job
    ]
    job = app.job
    return interview_probability(
        match_score=app.match_score or 0,
        resume=resume_data,
        job={
            "title": job.title,
            "description": job.description,
            "location": job.location,
            "remote": job.remote,
            "source": job.source,
            "matched_profile": (app.match_breakdown or {}).get("matched_role") or (app.match_breakdown or {}).get("matched_profile") or "",
            "matched_role": (app.match_breakdown or {}).get("matched_role") or "",
            "requirements_match": (app.tailored_resume or {}).get("requirements_match") or [],
        },
        history=history,
    )


@router.get("")
def list_applications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(Application.created_at.desc())
        .all()
    )
    return [_serialize(a, _probability_for(db, user, a)) for a in apps]


@router.get("/review-queue")
def review_queue(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id, Application.status == "action_required")
        .order_by(Application.created_at.desc())
        .all()
    )
    return [_serialize(app) for app in apps]


@router.get("/{application_id}/history")
def application_history(application_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    return {"id": app.id, "status": app.status, "history": history(db, app)}


@router.post("/{application_id}/status")
def update_status(
    application_id: str,
    payload: StatusUpdateIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    becoming_hired = payload.status == "hired" and app.status != "hired"
    try:
        record_status(db, user, app, payload.status, "manual")
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if becoming_hired:
        _limit_hired(user.id)
    invoice = None
    settings = get_settings_row(db)
    if payload.status == "hired":
        if settings.enabled and not user_accepted(user, settings):
            raise HTTPException(status_code=400, detail="Accept the current billing terms before marking hired")
        try:
            invoice = create_invoice(db, user, app.id, payload.first_month_salary_cents)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return {"application": _serialize(app), "invoice": invoice_payload(invoice, settings) if invoice else None}


@router.get("/{application_id}")
def get_application(application_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    return _serialize(app)


@router.post("/{application_id}/approve")
def approve_application(
    application_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if not user.mfa_enabled:
        raise HTTPException(status_code=403, detail="MFA required")
    app = approve_and_submit(db, user, app)
    return _serialize(app)


@router.get("/{application_id}/pdf")
def application_pdf(application_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if not app.pdf_object_key:
        raise HTTPException(status_code=404, detail="PDF not generated")
    if not app.pdf_object_key.startswith(f"users/{user.id}/"):
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        url = presign_get(app.pdf_object_key)
        return {"url": url, "expires_in": 60}
    except Exception:
        data = get_pdf(app.pdf_object_key)
        return Response(content=data, media_type="application/pdf")


@router.get("/{application_id}/pdf/download")
def application_pdf_download(application_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    app = db.get(Application, application_id)
    if not app or app.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if not app.pdf_object_key or not app.pdf_object_key.startswith(f"users/{user.id}/"):
        raise HTTPException(status_code=404, detail="PDF not generated")
    data = get_pdf(app.pdf_object_key)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="raptorscout-{application_id}.pdf"'},
    )
