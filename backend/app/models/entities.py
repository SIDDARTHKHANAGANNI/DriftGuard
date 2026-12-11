from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def uuid_str() -> str:
    return str(uuid.uuid4())


class TaskType(str, Enum):
    classification = \"classification\"
    regression = \"regression\"


class DriftStatus(str, Enum):
    none = \"none\"
    warn = \"warn\"
    critical = \"critical\"


class RecommendationAction(str, Enum):
    monitor = \"monitor\"
    investigate = \"investigate\"
    retrain = \"retrain\"


class AlertChannel(str, Enum):
    in_app = \"in_app\"
    email = \"email\"
    webhook = \"webhook\"


class Workspace(Base):
    __tablename__ = \"workspaces\"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    users: Mapped[list[User]] = relationship(back_populates=\"workspace\")
    models: Mapped[list[MLModel]] = relationship(back_populates=\"workspace\")


class User(Base):
    __tablename__ = \"users\"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    workspace_id: Mapped[str] = mapped_column(ForeignKey(\"workspaces.id\"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    workspace: Mapped[Workspace] = relationship(back_populates=\"users\")


class MLModel(Base):
    __tablename__ = \"models\"
    __table_args__ = (UniqueConstraint(\"workspace_id\", \"name\", \"version\", name=\"uq_model_version\"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    workspace_id: Mapped[str] = mapped_column(ForeignKey(\"workspaces.id\"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False, default=\"1\")
    task_type: Mapped[str] = mapped_column(String(32), nullable=False)
    feature_schema: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    baseline_stats: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    api_key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    window_size: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    check_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    workspace: Mapped[Workspace] = relationship(back_populates=\"models\")
    predictions: Mapped[list[PredictionLog]] = relationship(back_populates=\"model\")
    baselines: Mapped[list[BaselineDataset]] = relationship(back_populates=\"model\")
    drift_reports: Mapped[list[DriftReport]] = relationship(back_populates=\"model\")


class PredictionLog(Base):
    __tablename__ = \"prediction_logs\"
    __table_args__ = (
        Index(\"ix_prediction_model_ts\", \"model_id\", \"ts\"),
        UniqueConstraint(\"model_id\", \"request_id\", name=\"uq_prediction_request\"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    features: Mapped[dict] = mapped_column(JSON, nullable=False)
    prediction: Mapped[float | None] = mapped_column(Float, nullable=True)
    prediction_proba: Mapped[float | None] = mapped_column(Float, nullable=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)

    model: Mapped[MLModel] = relationship(back_populates=\"predictions\")


class GroundTruth(Base):
    __tablename__ = \"ground_truths\"
    __table_args__ = (UniqueConstraint(\"model_id\", \"request_id\", name=\"uq_ground_truth_request\"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    label: Mapped[float] = mapped_column(Float, nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class BaselineDataset(Base):
    __tablename__ = \"baseline_datasets\"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    stats: Mapped[dict] = mapped_column(JSON, nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    model: Mapped[MLModel] = relationship(back_populates=\"baselines\")


class DriftReport(Base):
    __tablename__ = \"drift_reports\"
    __table_args__ = (Index(\"ix_drift_model_window\", \"model_id\", \"window_end\"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    feature_results: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=DriftStatus.none.value)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default=\"\")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    model: Mapped[MLModel] = relationship(back_populates=\"drift_reports\")


class MetricSnapshot(Base):
    __tablename__ = \"metric_snapshots\"
    __table_args__ = (Index(\"ix_metric_model_ts\", \"model_id\", \"ts\"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AlertRule(Base):
    __tablename__ = \"alert_rules\"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    metric: Mapped[str] = mapped_column(String(100), nullable=False)  # e.g. overall_drift, auc, f1
    operator: Mapped[str] = mapped_column(String(10), nullable=False)  # gt, lt, gte, lte
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default=AlertChannel.in_app.value)
    webhook_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AlertEvent(Base):
    __tablename__ = \"alert_events\"
    __table_args__ = (Index(\"ix_alert_event_rule_ts\", \"rule_id\", \"ts\"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    rule_id: Mapped[str] = mapped_column(ForeignKey(\"alert_rules.id\"), index=True, nullable=False)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default=\"warn\")
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RetrainRecommendation(Base):
    __tablename__ = \"retrain_recommendations\"
    __table_args__ = (Index(\"ix_retrain_model_ts\", \"model_id\", \"ts\"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    model_id: Mapped[str] = mapped_column(ForeignKey(\"models.id\"), index=True, nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default=\"none\")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
