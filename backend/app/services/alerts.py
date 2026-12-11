from __future__ import annotations

import json
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.entities import AlertEvent, AlertRule, DriftReport, MLModel


def _compare(op: str, value: float, threshold: float) -> bool:
    if op == \"gt\":
        return value > threshold
    if op == \"gte\":
        return value >= threshold
    if op == \"lt\":
        return value < threshold
    if op == \"lte\":
        return value <= threshold
    return False


def _send_email(to_email: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg[\"Subject\"] = subject
    msg[\"From\"] = settings.smtp_from
    msg[\"To\"] = to_email
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
        if settings.smtp_use_tls:
            s.starttls()
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)


def _send_webhook(url: str, payload: dict[str, Any]) -> None:
    httpx.post(url, json=payload, timeout=10.0)


def _dispatch(rule: AlertRule, model: MLModel, detail: str, severity: str) -> None:
    subject = f\"[DriftGuard] {severity.upper()} alert for {model.name} ({model.version})\"
    if rule.channel == \"email\" and rule.email:
        _send_email(rule.email, subject, detail)
    elif rule.channel == \"webhook\" and rule.webhook_url:
        _send_webhook(rule.webhook_url, {
            \"model_id\": model.id,
            \"model_name\": model.name,
            \"model_version\": model.version,
            \"rule_id\": rule.id,
            \"metric\": rule.metric,
            \"severity\": severity,
            \"detail\": detail,
            \"ts\": datetime.now(timezone.utc).isoformat(),
        })
    # in_app: event record is enough


def evaluate_rules_for_model(db: Session, model: MLModel, report: DriftReport | None, perf: dict[str, Any] | None = None) -> list[AlertEvent]:
    rules = db.scalars(select(AlertRule).where(AlertRule.model_id == model.id, AlertRule.enabled.is_(True))).all()
    events: list[AlertEvent] = []
    perf = perf or {}

    metric_values: dict[str, float] = {}
    if report:
        metric_values[\"overall_drift\"] = float(report.overall_score)
        # per-feature drift scores
        for fname, finfo in (report.feature_results.get(\"features\") or {}).items():
            metric_values[f\"feature_drift:{fname}\"] = float(finfo.get(\"drift_score\", 0.0))
    for k, v in (perf.get(\"metrics\") or {}).items():
        metric_values[k] = float(v)
    if perf.get(\"decay_score\") is not None:
        metric_values[\"performance_decay_score\"] = float(perf[\"decay_score\"])

    now = datetime.now(timezone.utc)
    for rule in rules:
        value = metric_values.get(rule.metric)
        if value is None:
            continue
        triggered = _compare(rule.operator, value, float(rule.threshold))
        if not triggered:
            # auto-resolve open events for this rule
            open_events = db.scalars(select(AlertEvent).where(AlertEvent.rule_id == rule.id, AlertEvent.resolved.is_(False))).all()
            for ev in open_events:
                ev.resolved = True
                ev.resolved_at = now
            continue

        # cooldown/dedupe: skip if recent unresolved event exists within cooldown
        cooldown_since = now - timedelta(minutes=rule.cooldown_minutes)
        recent = db.scalar(
            select(AlertEvent)
            .where(AlertEvent.rule_id == rule.id, AlertEvent.resolved.is_(False), AlertEvent.ts >= cooldown_since)
            .order_by(AlertEvent.ts.desc())
        )
        if recent:
            continue

        severity = \"critical\" if rule.metric == \"overall_drift\" and value >= 0.5 else \"warn\"
        if rule.metric.endswith(\"_decay_score\") and value >= 0.3:
            severity = \"critical\"
        detail = f\"Rule {rule.metric} {rule.operator} {rule.threshold} triggered (value={value:.4f}) for model {model.name} v{model.version}.\"
        ev = AlertEvent(rule_id=rule.id, model_id=model.id, detail=detail, severity=severity, resolved=False)
        db.add(ev)
        db.flush()
        try:
            _dispatch(rule, model, detail, severity)
        except Exception as e:
            ev.detail = detail + f\" [dispatch_error: {e}]\"
        events.append(ev)

    return events
