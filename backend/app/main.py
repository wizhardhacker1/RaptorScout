import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import Base, engine
from app.routers import (
    activity,
    admin,
    admin_agents,
    agent,
    analytics,
    applications,
    auth,
    billing,
    bookmark,
    credentials,
    health,
    inbox,
    integrations,
    jobs,
    notifications,
    onboarding,
    preferences,
    resume,
    review,
    vault,
)
from app.services.storage import ensure_bucket


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    try:
        ensure_bucket()
    except Exception:
        logging.getLogger(__name__).exception("object storage bucket was not ready at startup")
    yield


settings = get_settings()
app = FastAPI(title="SierraX-RaptorScout API", version="1.0.0", lifespan=lifespan)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

app.include_router(health.router, prefix="/api")
app.include_router(activity.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(billing.router, prefix="/api")
app.include_router(resume.router, prefix="/api")
app.include_router(preferences.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(applications.router, prefix="/api")
app.include_router(credentials.router, prefix="/api")
app.include_router(inbox.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(admin_agents.router, prefix="/api")
app.include_router(integrations.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(review.router, prefix="/api")
app.include_router(bookmark.router, prefix="/api")
app.include_router(vault.router, prefix="/api")
app.include_router(onboarding.router, prefix="/api")
from app.routers import profile as profile_router

app.include_router(profile_router.router, prefix="/api")
