from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models.entities import MLModel, PredictionLog, MetricSnapshot, DriftReport, AlertEvent
from app.services.drift_service import run_drift_check
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name=\"app.workers.tasks.schedule_drift_checks\")
def schedule_drift_checks() -> dict:
    db = SessionLocal()
    triggered = 0
    try:
        models = db.scalars(select(MLModel)).all()
        now = datetime.now(timezone.utc)
        for model in models:
            # Determine if due based on last report
            last = db.scalar(
                select(DriftReport).where(DriftReport.model_id == model.id).order_by(DriftReport.window_end.desc())
            )
            interval = timedelta(minutes=model.check_interval_minutes or settings.default_check_interval_minutes)
            if last and last.created_at and (now - last.created_at) < interval:
                continue
            run_drift_check_for_model.delay(model.id)
            triggered += 1
        return {\"triggered\": triggered, \"models\": len(models)}
    finally:
        db.close()


@celery_app.task(name=\"app.workers.tasks.run_drift_check_for_model\")
def run_drift_check_for_model(model_id: str) -> dict:
    db = SessionLocal()
    try:
        model = db.get(MLModel, model_id)
        if not model:
            return {\"status\": \"not_found\", \"model_id\": model_id}
        report = run_drift_check(db, model)
        if report is None:
            return {\"status\": \"skipped\", \"model_id\": model_id, \"reason\": \"not_enough_data_or_baseline\"}
        logger.info(\"Drift check completed model=%s status=%s score=%s\", model_id, report.status, report.overall_score)
        return {\"status\": \"ok\", \"model_id\": model_id, \"report_id\": report.id, \"drift_status\": report.status, \"overall_score\": report.overall_score}
    except Exception:
        logger.exception(\"Drift check failed for model=%s\", model_id)
        raise
    finally:
        db.close()


@celery_app.task(name=\"app.workers.tasks.cleanup_old_data\")
def cleanup_old_data() -> dict:
    db = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.data_retention_days)
        deleted_preds = db.query(PredictionLog).filter(PredictionLog.ts < cutoff).delete(synchronize_session=False)
        deleted_metrics = db.query(MetricSnapshot).filter(MetricSnapshot.ts < cutoff).delete(synchronize_session=False)
        deleted_reports = db.query(DriftReport).filter(DriftReport.created_at < cutoff).delete(synchronize_session=False)
        db.commit()
        return {\"deleted_predictions\": deleted_preds, \"deleted_metrics\": deleted_metrics, \"deleted_reports\": deleted_reports}
    finally:
        db.close()
