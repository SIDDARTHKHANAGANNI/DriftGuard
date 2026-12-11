from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, get_model_by_api_key
from app.models.entities import MLModel, PredictionLog, User

router = APIRouter()


def _get_model(db: Session, user: User, model_id: str) -> MLModel:
    model = db.get(MLModel, model_id)
    if not model or model.workspace_id != user.workspace_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=\"Model not found\")
    return model


@router.get(\"/models/{model_id}/predictions/recent\")
def recent_predictions(
    model_id: str,
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _get_model(db, user, model_id)
    rows = db.scalars(
        select(PredictionLog).where(PredictionLog.model_id == model_id).order_by(PredictionLog.ts.desc()).limit(limit)
    ).all()
    out = []
    for r in reversed(rows):
        out.append({
            \"id\": r.id,
            \"ts\": r.ts.isoformat(),
            \"prediction\": r.prediction,
            \"prediction_proba\": r.prediction_proba,
            \"request_id\": r.request_id,
            \"features\": r.features,
        })
    return out
