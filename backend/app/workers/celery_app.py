from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "raptorscout",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "discover-jobs": {
            "task": "app.workers.tasks.discover_all_users",
            "schedule": crontab(minute=f"*/{max(settings.discovery_interval_minutes, 5)}"),
        },
        "process-applies": {
            "task": "app.workers.tasks.process_applies",
            "schedule": crontab(minute="*/10"),
        },
        "inbox-imap": {
            "task": "app.workers.tasks.poll_imap",
            "schedule": crontab(minute="*/5"),
        },
        "flush-apply-alerts": {
            "task": "app.workers.tasks.flush_apply_alerts",
            "schedule": crontab(minute="*/5"),
        },
        "daily-digest": {
            "task": "app.workers.tasks.send_daily_digests",
            "schedule": crontab(hour=13, minute=0),
        },
        "board-health": {
            "task": "app.workers.tasks.check_board_health",
            "schedule": crontab(minute="*/30"),
        },
    },
)
