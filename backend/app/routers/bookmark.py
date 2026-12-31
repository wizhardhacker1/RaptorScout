import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import BookmarkSave, Job, User
from app.services.dedupe import canonical_key
from app.ssrf import SSRFError, validate_public_url

router = APIRouter(prefix="/bookmark", tags=["bookmark"])

# Short-lived bookmark tokens live in process memory keyed by hash. Tests and single-process deploys are enough.
_TOKENS: dict[str, str] = {}


class BookmarkIn(BaseModel):
    token: str
    url: str
    title: str = ""


@router.post("/token")
def issue_token(user: User = Depends(get_current_user), _: None = Depends(require_csrf)):
    raw = secrets.token_urlsafe(24)
    _TOKENS[hashlib.sha256(raw.encode()).hexdigest()] = user.id
    return {"token": raw}


@router.post("/save")
def save_bookmark(payload: BookmarkIn, db: Session = Depends(get_db)):
    digest = hashlib.sha256(payload.token.encode()).hexdigest()
    user_id = _TOKENS.pop(digest, None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid bookmark token")
    try:
        validate_public_url(payload.url)
    except SSRFError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = BookmarkSave(user_id=user_id, url=payload.url, title=payload.title[:300])
    db.add(row)
    db.flush()
    job = Job(
        source="bookmark",
        external_id=row.id,
        company="",
        title=payload.title or payload.url,
        url=payload.url,
        apply_url=payload.url,
        canonical_key=canonical_key("", payload.title, "", payload.url),
        description="",
    )
    db.add(job)
    db.commit()
    return {"id": row.id, "url": row.url, "title": row.title, "scraped": False}
