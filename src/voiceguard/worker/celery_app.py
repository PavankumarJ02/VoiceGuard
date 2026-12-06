"""Celery application configured from VoiceGuard settings."""

from celery import Celery

from voiceguard.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "voiceguard",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["voiceguard.worker.tasks"],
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
        "recover-pending-jobs": {
            "task": "voiceguard.dispatch_pending_jobs",
            "schedule": 60.0,
        }
    },
)
