from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import AlertEvent, DriftReport, MetricSnapshot, MLModel


def compute_health_score(db: Session, model_id: str) -> dict:
    model = db.get(MLModel, model_id)
    if not model:
        return {\"model_id\": model_id, \"health_score\": 0.0, \"status\": \"unknown\", \"open_alerts\": 0}

    latest_drift = db.scalar(
        select(DriftReport).where(DriftReport.model_id == model_id).order_by(DriftReport.window_end.desc())
    )
    open_alerts = db.scalar(
        select(func.count()).select_from(AlertEvent).where(AlertEvent.model_id == model_id, AlertEvent.resolved.is_(False))
    ) or 0

    # Base 100, subtract drift and alerts
    score = 100.0
    drift_score = None
    drift_status = None
    if latest_drift:
        drift_score = latest_drift.overall_score
        drift_status = latest_drift.status
        # overall_score is 0..1 representing drift severity
        score -= min(60.0, latest_drift.overall_score * 100 * 0.6)
        if latest_drift.status == \"critical\":
            score -= 15
        elif latest_drift.status == \"warn\":
            score -= 5

    score -= min(25.0, open_alerts * 5)

    # Performance decay penalty: look at latest metric vs baseline metric named *_baseline if present
    # Simpler: check recent negative performance metrics snapshot tagged as decay
    decay = db.scalar(
        select(MetricSnapshot)
        .where(MetricSnapshot.model_id == model_id, MetricSnapshot.metric_name == \"performance_decay_score\")
        .order_by(MetricSnapshot.ts.desc())
    )
    if decay:
        score -= min(20.0, max(0.0, decay.value) * 100 * 0.2)

    score = max(0.0, min(100.0, round(score, 1)))
    if score >= 80:
        status = \"healthy\"
    elif score >= 50:
        status = \"warning\"
    else:
        status = \"critical\"

    return {
        \"model_id\": model_id,
        \"health_score\": score,
        \"status\": status,
        \"latest_drift_score\": drift_score,
        \"latest_drift_status\": drift_status,
        \"open_alerts\": int(open_alerts),
    }
