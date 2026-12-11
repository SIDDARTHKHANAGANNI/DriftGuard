from celery import Celery

from app.config import settings

celery_app = Celery(
    \"driftguard\",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[\"app.workers.tasks\"],
)

celery_app.conf.update(
    task_serializer=\"json\",
    accept_content=[\"json\"],
    result_serializer=\"json\",
    timezone=\"UTC\",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
)

# Beat schedule: run periodic drift checks every minute; task decides which models are due.
celery_app.conf.beat_schedule = {
    \"drift-check-scheduler\": {
        \"task\": \"app.workers.tasks.schedule_drift_checks\",
        \"schedule\": 60.0,
    },
    \"data-retention-cleanup\": {
        \"task\": \"app.workers.tasks.cleanup_old_data\",
        \"schedule\": 3600.0 * 24,
    },
}
