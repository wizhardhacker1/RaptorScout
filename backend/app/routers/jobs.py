import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import Job, User
from app.services.pipeline import discover_for_user

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jobs = db.query(Job).order_by(Job.discovered_at.desc()).limit(200).all()
    return [
        {
            "id": j.id,
            "source": j.source,
            "company": j.company,
            "title": j.title,
            "location": j.location,
            "remote": j.remote,
            "url": j.url,
            "salary_min": j.salary_min,
            "salary_max": j.salary_max,
        }
        for j in jobs
    ]


@router.post("/discover")
def trigger_discover(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    # Run inline so the smoke path does not depend on worker timing; workers still run the same function.
    created = discover_for_user(db, user)
    try:
        from app.workers.tasks import discover_user

        discover_user.delay(user.id)
    except Exception:
        logging.getLogger(__name__).exception("background discovery enqueue failed")
    return {"created": created}
