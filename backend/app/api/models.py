from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, get_model_by_api_key
from app.models.entities import (
    AlertEvent,
    AlertRule,
    BaselineDataset,
    DriftReport,
    MetricSnapshot,
    MLModel,
    RetrainRecommendation,
    User,
)
from app.schemas.schemas import (
    AlertEventOut,
    AlertRuleCreate,
    AlertRuleOut,
    BaselineUpload,
    DriftReportOut,
    HealthScoreOut,
    MetricSnapshotOut,
    ModelCreate,
    ModelCreatedOut,
    ModelOut,
    ModelUpdate,
    RetrainRecommendationOut,
)
from app.services.api_keys import generate_api_key, hash_api_key, key_prefix
from app.services.health import compute_health_score

router = APIRouter()


def _get_model_for_user(db: Session, user: User, model_id: str) -> MLModel:
    model = db.get(MLModel, model_id)
    if not model or model.workspace_id != user.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=\"Model not found\")
    return model


@router.post(\"\", response_model=ModelCreatedOut)
def create_model(payload: ModelCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ModelCreatedOut:
    existing = db.scalar(
        select(MLModel).where(
            MLModel.workspace_id == user.workspace_id,
            MLModel.name == payload.name,
            MLModel.version == payload.version,
        )
    )
    if existing:
        raise HTTPException(status_code=400, detail=\"Model with this name and version already exists\")
    raw_key = generate_api_key()
    model = MLModel(
        workspace_id=user.workspace_id,
        name=payload.name,
        version=payload.version,
        task_type=payload.task_type,
        feature_schema=payload.feature_schema,
        baseline_stats=payload.baseline_stats,
        api_key_hash=hash_api_key(raw_key),
        api_key_prefix=key_prefix(raw_key),
        window_size=payload.window_size,
        check_interval_minutes=payload.check_interval_minutes,
    )
    db.add(model)
    db.flush()
    if payload.baseline_stats:
        db.add(BaselineDataset(model_id=model.id, stats=payload.baseline_stats, sample_size=int(payload.baseline_stats.get(\"sample_size\", 0))))
    db.commit()
    db.refresh(model)
    out = ModelOut.model_validate(model).model_dump()
    out[\"api_key\"] = raw_key
    return ModelCreatedOut(**out)


@router.get(\"\", response_model=list[ModelOut])
def list_models(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[ModelOut]:
    models = db.scalars(select(MLModel).where(MLModel.workspace_id == user.workspace_id).order_by(MLModel.created_at.desc())).all()
    result: list[ModelOut] = []
    for m in models:
        health = compute_health_score(db, m.id)
        data = ModelOut.model_validate(m).model_dump()
        data[\"health_score\"] = health[\"health_score\"]
        data[\"latest_status\"] = health[\"status\"]
        result.append(ModelOut(**data))
    return result


@router.get(\"/{model_id}\", response_model=ModelOut)
def get_model(model_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ModelOut:
    model = _get_model_for_user(db, user, model_id)
    health = compute_health_score(db, model.id)
    data = ModelOut.model_validate(model).model_dump()
    data[\"health_score\"] = health[\"health_score\"]
    data[\"latest_status\"] = health[\"status\"]
    return ModelOut(**data)


@router.patch(\"/{model_id}\", response_model=ModelOut)
def update_model(model_id: str, payload: ModelUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ModelOut:
    model = _get_model_for_user(db, user, model_id)
    if payload.window_size is not None:
        model.window_size = payload.window_size
    if payload.check_interval_minutes is not None:
        model.check_interval_minutes = payload.check_interval_minutes
    if payload.feature_schema is not None:
        model.feature_schema = payload.feature_schema
    db.commit()
    db.refresh(model)
    health = compute_health_score(db, model.id)
    data = ModelOut.model_validate(model).model_dump()
    data[\"health_score\"] = health[\"health_score\"]
    data[\"latest_status\"] = health[\"status\"]
    return ModelOut(**data)


@router.post(\"/{model_id}/baseline\", response_model=ModelOut)
def upload_baseline(model_id: str, payload: BaselineUpload, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ModelOut:
    model = _get_model_for_user(db, user, model_id)
    model.baseline_stats = payload.stats
    db.add(BaselineDataset(model_id=model.id, stats=payload.stats, sample_size=payload.sample_size))
    db.commit()
    db.refresh(model)
    return ModelOut.model_validate(model)


@router.get(\"/{model_id}/health\", response_model=HealthScoreOut)
def model_health(model_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> HealthScoreOut:
    _get_model_for_user(db, user, model_id)
    return HealthScoreOut(**compute_health_score(db, model_id))


@router.get(\"/{model_id}/drift-reports\", response_model=list[DriftReportOut])
def list_drift_reports(
    model_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[DriftReport]:
    _get_model_for_user(db, user, model_id)
    return db.scalars(
        select(DriftReport).where(DriftReport.model_id == model_id).order_by(DriftReport.window_end.desc()).limit(limit).offset(offset)
    ).all()


@router.get(\"/{model_id}/metrics\", response_model=list[MetricSnapshotOut])
def list_metrics(
    model_id: str,
    metric_name: str | None = None,
    limit: int = Query(default=200, ge=1, le=2000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[MetricSnapshot]:
    _get_model_for_user(db, user, model_id)
    stmt = select(MetricSnapshot).where(MetricSnapshot.model_id == model_id)
    if metric_name:
        stmt = stmt.where(MetricSnapshot.metric_name == metric_name)
    stmt = stmt.order_by(MetricSnapshot.ts.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.get(\"/{model_id}/recommendations\", response_model=list[RetrainRecommendationOut])
def list_recommendations(
    model_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[RetrainRecommendation]:
    _get_model_for_user(db, user, model_id)
    return db.scalars(
        select(RetrainRecommendation).where(RetrainRecommendation.model_id == model_id).order_by(RetrainRecommendation.ts.desc()).limit(limit)
    ).all()


@router.post(\"/{model_id}/check\", response_model=DriftReportOut)
def trigger_check(model_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DriftReport:
    model = _get_model_for_user(db, user, model_id)
    from app.services.drift_service import run_drift_check

    report = run_drift_check(db, model)
    if report is None:
        raise HTTPException(status_code=400, detail=\"Not enough data or missing baseline to run drift check\")
    return report


# SDK-facing: register baseline via API key
@router.post(\"/sdk/register-baseline\", response_model=dict)
def sdk_register_baseline(payload: BaselineUpload, model: MLModel = Depends(get_model_by_api_key), db: Session = Depends(get_db)) -> dict:
    model.baseline_stats = payload.stats
    db.add(BaselineDataset(model_id=model.id, stats=payload.stats, sample_size=payload.sample_size))
    db.commit()
    return {\"status\": \"ok\", \"model_id\": model.id}
