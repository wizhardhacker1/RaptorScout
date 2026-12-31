from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Application, User

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
def analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = db.query(Application).filter(Application.user_id == user.id).all()
    by_title: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "interview": 0, "rejected": 0, "applied": 0})
    by_source: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "interview": 0, "rejected": 0, "applied": 0})
    for app in apps:
        title = app.job.title
        source = app.job.source
        for bucket, key in ((by_title, title), (by_source, source)):
            bucket[key]["total"] += 1
            if app.status in bucket[key]:
                bucket[key][app.status] += 1
            if app.status == "interview":
                bucket[key]["interview"] += 0  # already counted if key exists; keep explicit
        if app.status == "interview":
            by_title[title]["interview"] += 0
    def rates(table):
        out = []
        for key, row in table.items():
            appliedish = max(row["applied"] + row["interview"] + row["rejected"], 1)
            out.append(
                {
                    "key": key,
                    **row,
                    "interview_rate": round(row["interview"] / appliedish, 3),
                    "reject_rate": round(row["rejected"] / appliedish, 3),
                }
            )
        return out

    return {
        "total": len(apps),
        "by_status": {s: sum(1 for a in apps if a.status == s) for s in ["queued", "applied", "action_required", "interview", "rejected"]},
        "by_title": rates(by_title),
        "by_source": rates(by_source),
    }
