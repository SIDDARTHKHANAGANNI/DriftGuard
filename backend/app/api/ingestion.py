from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import get_model_by_api_key
from app.models.entities import GroundTruth, MLModel, PredictionLog
from app.redis_client import get_redis
from app.schemas.schemas import IngestResult, LabelBatchIn, PredictionBatchIn

router = APIRouter()


def _rate_limit(model_id: str) -> None:
    r = get_redis()
    key = f\"rl:ingest:{model_id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}\"
    try:
        count = r.incr(key)
        if count == 1:
            r.expire(key, 120)
        if count > settings.rate_limit_per_minute:
            raise HTTPException(status_code=429, detail=\"Rate limit exceeded\")
    except HTTPException:
        raise
    except Exception:
        # If redis is down, fail open for local/dev.
        return


def _validate_features(model: MLModel, features: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    schema = model.feature_schema or {}
    if not schema:
        return errors
    for name, spec in schema.items():
        required = True
        ftype = None
        if isinstance(spec, dict):
            required = bool(spec.get(\"required\", True))
            ftype = spec.get(\"type\")
        elif isinstance(spec, str):
            ftype = spec
        if required and name not in features:
            errors.append(f\"{name}: missing required feature\")
            continue
        if name in features and ftype is not None:
            val = features[name]
            if val is None:
                continue
            if ftype in (\"float\", \"number\") and not isinstance(val, (int, float)):
                errors.append(f\"{name}: expected number\")
            if ftype in (\"int\", \"integer\") and not (isinstance(val, int) and not isinstance(val, bool)):
                errors.append(f\"{name}: expected integer\")
            if ftype in (\"str\", \"string\", \"category\") and not isinstance(val, str):
                errors.append(f\"{name}: expected string\")
            if ftype == \"bool\" and not isinstance(val, bool):
                errors.append(f\"{name}: expected bool\")
    return errors


@router.post(\"/predictions\", response_model=IngestResult)
def ingest_predictions(
    payload: PredictionBatchIn,
    model: MLModel = Depends(get_model_by_api_key),
    db: Session = Depends(get_db),
) -> IngestResult:
    _rate_limit(model.id)
    accepted = 0
    duplicates = 0
    errors: list[str] = []
    for i, item in enumerate(payload.predictions):
        ferrs = _validate_features(model, item.features)
        if ferrs:
            errors.append(f\"row {i}: {'; '.join(ferrs)}\")
            continue
        req_id = item.request_id or str(uuid.uuid4())
        row = PredictionLog(
            model_id=model.id,
            ts=item.ts or datetime.now(timezone.utc),
            features=item.features,
            prediction=float(item.prediction) if item.prediction is not None else None,
            prediction_proba=float(item.proba) if item.proba is not None else None,
            request_id=req_id,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
            accepted += 1
        except IntegrityError:
            duplicates += 1
        except Exception as e:
            errors.append(f\"row {i}: {e}\")
    db.commit()
    return IngestResult(accepted=accepted, duplicates=duplicates, errors=errors[:50])


@router.post(\"/labels\", response_model=IngestResult)
def ingest_labels(
    payload: LabelBatchIn,
    model: MLModel = Depends(get_model_by_api_key),
    db: Session = Depends(get_db),
) -> IngestResult:
    _rate_limit(model.id)
    accepted = 0
    duplicates = 0
    errors: list[str] = []
    for i, item in enumerate(payload.labels):
        row = GroundTruth(
            model_id=model.id,
            request_id=item.request_id,
            label=float(item.label),
            ts=item.ts or datetime.now(timezone.utc),
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
            accepted += 1
        except IntegrityError:
            duplicates += 1
        except Exception as e:
            errors.append(f\"row {i}: {e}\")
    db.commit()
    return IngestResult(accepted=accepted, duplicates=duplicates, errors=errors[:50])
