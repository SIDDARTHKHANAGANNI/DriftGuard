from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models.entities import AlertEvent, AlertRule, MLModel, User
from app.schemas.schemas import AlertEventOut, AlertRuleCreate, AlertRuleOut

router = APIRouter()


def _get_model(db: Session, user: User, model_id: str) -> MLModel:
    model = db.get(MLModel, model_id)
    if not model or model.workspace_id != user.workspace_id:
        raise HTTPException(status_code=404, detail=\"Model not found\")
    return model


@router.get(\"/models/{model_id}/rules\", response_model=list[AlertRuleOut])
def list_rules(model_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[AlertRule]:
    _get_model(db, user, model_id)
    return db.scalars(select(AlertRule).where(AlertRule.model_id == model_id).order_by(AlertRule.created_at.desc())).all()


@router.post(\"/models/{model_id}/rules\", response_model=AlertRuleOut)
def create_rule(model_id: str, payload: AlertRuleCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AlertRule:
    _get_model(db, user, model_id)
    rule = AlertRule(model_id=model_id, **payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete(\"/rules/{rule_id}\")
def delete_rule(rule_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    rule = db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail=\"Rule not found\")
    _get_model(db, user, rule.model_id)
    db.delete(rule)
    db.commit()
    return {\"status\": \"deleted\"}


@router.get(\"/events\", response_model=list[AlertEventOut])
def list_events(
    model_id: str | None = None,
    unresolved_only: bool = False,
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[AlertEvent]:
    stmt = select(AlertEvent).join(AlertRule, AlertRule.id == AlertEvent.rule_id).join(MLModel, MLModel.id == AlertEvent.model_id).where(MLModel.workspace_id == user.workspace_id)
    if model_id:
        _get_model(db, user, model_id)
        stmt = stmt.where(AlertEvent.model_id == model_id)
    if unresolved_only:
        stmt = stmt.where(AlertEvent.resolved.is_(False))
    stmt = stmt.order_by(AlertEvent.ts.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.post(\"/events/{event_id}/resolve\", response_model=AlertEventOut)
def resolve_event(event_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AlertEvent:
    ev = db.get(AlertEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail=\"Event not found\")
    _get_model(db, user, ev.model_id)
    ev.resolved = True
    from datetime import datetime, timezone
    ev.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ev)
    return ev
