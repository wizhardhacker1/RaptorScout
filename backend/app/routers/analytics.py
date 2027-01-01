from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Application, User

router = APIRouter(prefix="/analytics", tags=["analytics"])

BANDS = [(0, 69, "0-69"), (70, 84, "70-84"), (85, 100, "85-100")]
OUTCOME = {"interview", "offer", "hired"}


def _rate_trend(apps: list[Application]) -> list[dict]:
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"submitted": 0, "interview": 0, "response": 0})
    for app in apps:
        stamp = app.submitted_at or app.created_at
        if not stamp:
            continue
        day = stamp.date().isoformat()
        if app.status in {"applied", "viewed", "interview", "offer", "hired", "rejected"}:
            buckets[day]["submitted"] += 1
        if app.status in {"viewed", "interview", "offer", "hired", "rejected"}:
            buckets[day]["response"] += 1
        if app.status in {"interview", "offer", "hired"}:
            buckets[day]["interview"] += 1
    out = []
    for day, row in sorted(buckets.items()):
        base = max(row["submitted"], 1)
        out.append(
            {
                "date": day,
                "interview_rate": round(row["interview"] / base, 3),
                "response_rate": round(row["response"] / base, 3),
                "submitted": row["submitted"],
            }
        )
    return out


def _band(score: int) -> str:
    for low, high, label in BANDS:
        if low <= score <= high:
            return label
    return "0-69"


@router.get("")
def analytics(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    source: str = Query(default="", max_length=40),
    rule: str = Query(default="", max_length=20),
):
    apps = db.query(Application).filter(Application.user_id == user.id).all()
    if source:
        apps = [app for app in apps if app.job and app.job.source == source]
    if rule == "auto":
        apps = [app for app in apps if (app.match_score or 0) >= (user.auto_submit_threshold or 85)]
    elif rule == "review":
        floor = user.review_floor or 70
        ceiling = user.auto_submit_threshold or 85
        apps = [app for app in apps if floor <= (app.match_score or 0) < ceiling]
    elif rule == "skip":
        apps = [app for app in apps if (app.match_score or 0) < (user.review_floor or 70)]
    by_title: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "interview": 0, "rejected": 0, "applied": 0, "offer": 0})
    by_source: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "interview": 0, "offer": 0, "rejected": 0, "applied": 0})
    distribution = {"0-69": 0, "70-84": 0, "85-100": 0}
    band_outcomes: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "interview": 0, "offer": 0})
    daily: dict[str, int] = defaultdict(int)
    for app in apps:
        title = app.job.title
        source = app.job.source
        band = _band(app.match_score or 0)
        distribution[band] += 1
        band_outcomes[band]["total"] += 1
        if app.status in {"interview", "offer", "hired"}:
            band_outcomes[band]["interview"] += 1
        if app.status in {"offer", "hired"}:
            band_outcomes[band]["offer"] += 1
        for bucket, key in ((by_title, title), (by_source, source)):
            bucket[key]["total"] += 1
            if app.status in bucket[key]:
                bucket[key][app.status] += 1
        if app.submitted_at:
            daily[app.submitted_at.date().isoformat()] += 1
        elif app.status in {"applied", "interview", "offer", "hired", "rejected"} and app.created_at:
            daily[app.created_at.date().isoformat()] += 1

    def rates(table):
        out = []
        for key, row in table.items():
            appliedish = max(row.get("applied", 0) + row.get("interview", 0) + row.get("offer", 0) + row.get("rejected", 0), 1)
            out.append(
                {
                    "key": key,
                    **row,
                    "interview_rate": round(row.get("interview", 0) / appliedish, 3),
                    "offer_rate": round(row.get("offer", 0) / appliedish, 3),
                    "reject_rate": round(row.get("rejected", 0) / appliedish, 3),
                }
            )
        return out

    prefs = user.preferences
    cap = prefs.daily_apply_cap if prefs else 10
    threshold = user.auto_submit_threshold or 85
    today = datetime.now(timezone.utc).date().isoformat()
    hints = []
    high = band_outcomes["85-100"]
    mid = band_outcomes["70-84"]
    if high["total"] and mid["total"] and (mid["interview"] / mid["total"]) >= (high["interview"] / max(high["total"], 1)):
        hints.append("Interview rate in the 70-84 band is close to the 85-100 band. Consider lowering the auto-approve threshold.")
    if daily.get(today, 0) >= cap:
        hints.append("Today's volume reached the daily cap. Raise the cap only if review quality is holding.")
    elif sum(daily.values()) and max(daily.values()) < max(1, cap // 2):
        hints.append("Daily volume is well under the cap. The threshold may be limiting matches more than the cap.")
    if not hints:
        hints.append("Keep the current threshold and cap until more interview outcomes arrive.")

    return {
        "total": len(apps),
        "by_status": {
            s: sum(1 for a in apps if a.status == s)
            for s in ["queued", "applied", "viewed", "action_required", "interview", "offer", "hired", "rejected", "withdrawn"]
        },
        "by_title": rates(by_title),
        "by_source": rates(by_source),
        "score_distribution": distribution,
        "outcomes_by_band": {
            label: {
                **band_outcomes[label],
                "interview_rate": round(band_outcomes[label]["interview"] / max(band_outcomes[label]["total"], 1), 3),
                "offer_rate": round(band_outcomes[label]["offer"] / max(band_outcomes[label]["total"], 1), 3),
            }
            for label in distribution
        },
        "daily_volume": [{"date": day, "count": count, "cap": cap} for day, count in sorted(daily.items())],
        "rate_trend": _rate_trend(apps),
        "sources": sorted({app.job.source for app in db.query(Application).filter(Application.user_id == user.id).all() if app.job}),
        "filter": {"source": source, "rule": rule},
        "threshold": threshold,
        "daily_cap": cap,
        "hints": hints,
    }
