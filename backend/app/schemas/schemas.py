from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


# Auth
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    workspace_name: str = Field(default=\"My Workspace\", min_length=1, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = \"bearer\"


class UserOut(BaseModel):
    id: str
    email: str
    workspace_id: str
    created_at: datetime

    model_config = {\"from_attributes\": True}


# Models
class ModelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(default=\"1\", min_length=1, max_length=100)
    task_type: Literal[\"classification\", \"regression\"]
    feature_schema: dict[str, Any] = Field(default_factory=dict)
    baseline_stats: dict[str, Any] = Field(default_factory=dict)
    window_size: int = Field(default=500, ge=50, le=100000)
    check_interval_minutes: int = Field(default=5, ge=1, le=1440)


class ModelUpdate(BaseModel):
    window_size: int | None = Field(default=None, ge=50, le=100000)
    check_interval_minutes: int | None = Field(default=None, ge=1, le=1440)
    feature_schema: dict[str, Any] | None = None


class ModelOut(BaseModel):
    id: str
    workspace_id: str
    name: str
    version: str
    task_type: str
    feature_schema: dict[str, Any]
    baseline_stats: dict[str, Any]
    api_key_prefix: str
    window_size: int
    check_interval_minutes: int
    created_at: datetime
    health_score: float | None = None
    latest_status: str | None = None

    model_config = {\"from_attributes\": True}


class ModelCreatedOut(ModelOut):
    api_key: str  # returned only once


# Ingestion
class PredictionIn(BaseModel):
    request_id: str | None = Field(default=None, max_length=128)
    ts: datetime | None = None
    features: dict[str, Any]
    prediction: float | int | None = None
    proba: float | None = Field(default=None, ge=0, le=1)


class PredictionBatchIn(BaseModel):
    predictions: list[PredictionIn] = Field(min_length=1, max_length=5000)


class LabelIn(BaseModel):
    request_id: str = Field(min_length=1, max_length=128)
    label: float | int
    ts: datetime | None = None


class LabelBatchIn(BaseModel):
    labels: list[LabelIn] = Field(min_length=1, max_length=5000)


class IngestResult(BaseModel):
    accepted: int
    duplicates: int = 0
    errors: list[str] = []


# Baseline
class BaselineUpload(BaseModel):
    stats: dict[str, Any]
    sample_size: int = 0


# Drift / metrics
class DriftReportOut(BaseModel):
    id: str
    model_id: str
    window_start: datetime
    window_end: datetime
    feature_results: dict[str, Any]
    overall_score: float
    status: str
    summary: str
    created_at: datetime

    model_config = {\"from_attributes\": True}


class MetricSnapshotOut(BaseModel):
    id: str
    model_id: str
    ts: datetime
    metric_name: str
    value: float
    window_start: datetime | None
    window_end: datetime | None
    sample_size: int

    model_config = {\"from_attributes\": True}


# Alerts
class AlertRuleCreate(BaseModel):
    metric: str = Field(min_length=1, max_length=100)
    operator: Literal[\"gt\", \"lt\", \"gte\", \"lte\"]
    threshold: float
    channel: Literal[\"in_app\", \"email\", \"webhook\"] = \"in_app\"
    webhook_url: str | None = None
    email: EmailStr | None = None
    cooldown_minutes: int = Field(default=30, ge=1, le=10080)
    enabled: bool = True


class AlertRuleOut(BaseModel):
    id: str
    model_id: str
    metric: str
    operator: str
    threshold: float
    channel: str
    webhook_url: str | None
    email: str | None
    cooldown_minutes: int
    enabled: bool
    created_at: datetime

    model_config = {\"from_attributes\": True}


class AlertEventOut(BaseModel):
    id: str
    rule_id: str
    model_id: str
    ts: datetime
    detail: str
    severity: str
    resolved: bool
    resolved_at: datetime | None

    model_config = {\"from_attributes\": True}


class RetrainRecommendationOut(BaseModel):
    id: str
    model_id: str
    ts: datetime
    action: str
    reasoning: str
    severity: str
    confidence: float

    model_config = {\"from_attributes\": True}


class HealthScoreOut(BaseModel):
    model_id: str
    health_score: float
    status: str
    latest_drift_score: float | None = None
    latest_drift_status: str | None = None
    open_alerts: int = 0
