from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import Application, User
from app.services.pipeline import approve_application as approve_and_submit
from app.services.storage import get_pdf, presign_get

router = APIRouter(prefix="/applications", tags=["applications"])


def _serialize(app: Application) -> dict:
    job = app.job
    return {
        "id": app.id,
        "status": app.status,
        "match_score": app.match_score,
        "match_explanation": app.match_explanation or [],
        "match_breakdown": app.match_breakdown or {},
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
        "job": {
            "id": job.id,
            "source": job.source,
            "company": job.company,
            "title": job.title,
            "location": job.location,
            "url": job.url,
            "apply_url": job.apply_url,
        },
    }


@router.get("")
def list_applications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = (
        db.query(Application)
        .filter(Application.user_id == user.id)
        .order_by(Application.created_at.desc())
        .all()
    )
    return [_serialize(a) for a in apps]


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
