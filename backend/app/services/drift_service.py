from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.detectors.multivariate import multivariate_domain_classifier
from app.detectors.numeric import DetectorResult
from app.detectors.runner import compute_baseline_stats, run_feature_drift
from app.models.entities import (
    AlertRule,
    DriftReport,
    GroundTruth,
    MetricSnapshot,
    MLModel,
    PredictionLog,
    RetrainRecommendation,
)
from app.services.alerts import evaluate_rules_for_model
from app.services.performance import compute_performance_metrics
from app.services.recommendation import build_recommendation
from app.services.root_cause import build_root_cause


def _rows_to_df(rows: list[PredictionLog]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    records = []
    for r in rows:
        rec = dict(r.features or {})
        rec[\"__prediction__\"] = r.prediction
        rec[\"__proba__\"] = r.prediction_proba
        rec[\"__ts__\"] = r.ts
        rec[\"__request_id__\"] = r.request_id
        records.append(rec)
    return pd.DataFrame(records)


def run_drift_check(db: Session, model: MLModel, window_size: int | None = None) -> DriftReport | None:
    baseline = model.baseline_stats or {}
    if not baseline.get(\"features\") and not baseline.get(\"prediction_stats\"):
        return None

    n = window_size or model.window_size or 500
    rows = db.scalars(
        select(PredictionLog)
        .where(PredictionLog.model_id == model.id)
        .order_by(PredictionLog.ts.desc())
        .limit(n)
    ).all()
    rows = list(reversed(rows))
    if len(rows) < 30:
        return None

    df = _rows_to_df(rows)
    window_start = rows[0].ts
    window_end = rows[-1].ts

    feature_schema = model.feature_schema or {}
    # exclude internal cols
    feature_cols = [c for c in df.columns if not c.startswith(\"__\")]
    feature_df = df[feature_cols].copy() if feature_cols else pd.DataFrame()

    drift_result = run_feature_drift(baseline, feature_df, feature_schema)

    # Prediction drift
    pred_results: dict[str, Any] = {}
    pred_scores: list[float] = []
    if baseline.get(\"prediction_stats\"):
        pred_series = df[\"__prediction__\"].dropna().astype(float).tolist() if \"__prediction__\" in df else []
        if pred_series:
            from app.detectors.numeric import jensen_shannon_numeric, ks_test, psi_numeric, wasserstein
            bpred = baseline[\"prediction_stats\"].get(\"values\", [])
            # reconstruct from hist if needed
            if not bpred and baseline[\"prediction_stats\"].get(\"hist\"):
                from app.detectors.runner import _baseline_to_values
                bpred = _baseline_to_values({**baseline[\"prediction_stats\"], \"type\": \"numeric\"}, n=max(len(pred_series), 200))
            if bpred:
                for res in [
                    psi_numeric(np.array(bpred), np.array(pred_series)),
                    ks_test(np.array(bpred), np.array(pred_series)),
                    wasserstein(np.array(bpred), np.array(pred_series)),
                    jensen_shannon_numeric(np.array(bpred), np.array(pred_series)),
                ]:
                    pred_results[res.name] = asdict(res)
                    pred_scores.append(res.score)
    proba_results: dict[str, Any] = {}
    if baseline.get(\"proba_stats\") and \"__proba__\" in df:
        proba_series = df[\"__proba__\"].dropna().astype(float).tolist()
        if proba_series:
            from app.detectors.numeric import jensen_shannon_numeric, ks_test, psi_numeric, wasserstein
            from app.detectors.runner import _baseline_to_values
            bproba = baseline[\"proba_stats\"].get(\"values\", [])
            if not bproba and baseline[\"proba_stats\"].get(\"hist\"):
                bproba = _baseline_to_values({**baseline[\"proba_stats\"], \"type\": \"numeric\"}, n=max(len(proba_series), 200))
            if bproba:
                for res in [
                    psi_numeric(np.array(bproba), np.array(proba_series)),
                    ks_test(np.array(bproba), np.array(proba_series)),
                    wasserstein(np.array(bproba), np.array(proba_series)),
                    jensen_shannon_numeric(np.array(bproba), np.array(proba_series)),
                ]:
                    proba_results[res.name] = asdict(res)
                    pred_scores.append(res.score)

    # Multivariate drift
    mv_result = None
    if baseline.get(\"baseline_sample\"):
        bdf = pd.DataFrame(baseline[\"baseline_sample\"])
        mv = multivariate_domain_classifier(bdf, feature_df)
        mv_result = asdict(mv)
    else:
        # try reconstructing from stats (sample per feature)
        try:
            from app.detectors.runner import _baseline_to_values
            b_features = baseline.get(\"features\", {})
            recon = {}
            for fname, fstat in b_features.items():
                vals = _baseline_to_values(fstat, n=min(len(feature_df), 500))
                if vals:
                    recon[fname] = vals
            if recon:
                bdf = pd.DataFrame(recon)
                mv = multivariate_domain_classifier(bdf, feature_df)
                mv_result = asdict(mv)
        except Exception as e:
            mv_result = {\"name\": \"domain_classifier_auc\", \"error\": str(e), \"score\": 0.0, \"severity\": \"none\"}

    # Combine overall
    feature_overall = float(drift_result.get(\"overall_score\", 0.0))
    pred_overall = float(np.mean(pred_scores)) if pred_scores else 0.0
    mv_score = float((mv_result or {}).get(\"score\", 0.0) or 0.0)
    overall = max(feature_overall, pred_overall * 0.8, mv_score * 0.8)
    # blend
    overall = float(min(1.0, 0.6 * feature_overall + 0.2 * pred_overall + 0.2 * mv_score))

    sev_rank = {\"none\": 0, \"warn\": 1, \"critical\": 2}
    max_sev = drift_result.get(\"status\", \"none\")
    for s in [pred_results.get(k, {}).get(\"severity\", \"none\") for k in pred_results]:
        if sev_rank.get(s, 0) > sev_rank.get(max_sev, 0):
            max_sev = s
    if mv_result and sev_rank.get(mv_result.get(\"severity\", \"none\"), 0) > sev_rank.get(max_sev, 0):
        max_sev = mv_result.get(\"severity\", \"none\")
    status = \"critical\" if overall >= 0.5 or max_sev == \"critical\" else \"warn\" if overall >= 0.2 or max_sev == \"warn\" else \"none\"
    overall = round(overall, 4)

    # Root cause / summary
    root = build_root_cause(baseline, feature_df, drift_result, model.task_type)

    summary = root[\"summary\"]

    report = DriftReport(
        model_id=model.id,
        window_start=window_start,
        window_end=window_end,
        feature_results={
            **drift_result,
            \"prediction_drift\": pred_results,
            \"proba_drift\": proba_results,
            \"multivariate\": mv_result,
            \"root_cause\": root,
        },
        overall_score=overall,
        status=status,
        summary=summary,
    )
    db.add(report)
    db.flush()

    # Metric snapshots for drift
    db.add(MetricSnapshot(model_id=model.id, metric_name=\"drift_overall_score\", value=overall, window_start=window_start, window_end=window_end, sample_size=len(rows)))
    db.add(MetricSnapshot(model_id=model.id, metric_name=\"drifted_feature_count\", value=float(len(drift_result.get(\"drifted_features\", []))), window_start=window_start, window_end=window_end, sample_size=len(rows)))

    # Performance metrics (if labels exist)
    perf = compute_performance_metrics(db, model, window_start, window_end)
    for name, val in perf.get(\"metrics\", {}).items():
        db.add(MetricSnapshot(model_id=model.id, metric_name=name, value=float(val), window_start=window_start, window_end=window_end, sample_size=perf.get(\"sample_size\", 0)))
    if perf.get(\"decay_score\") is not None:
        db.add(MetricSnapshot(model_id=model.id, metric_name=\"performance_decay_score\", value=float(perf[\"decay_score\"]), window_start=window_start, window_end=window_end, sample_size=perf.get(\"sample_size\", 0)))

    # Recommendation
    rec = build_recommendation(
        drift_status=status,
        drift_score=overall,
        drift_result=drift_result,
        perf=perf,
        sample_size=len(rows),
    )
    db.add(RetrainRecommendation(
        model_id=model.id,
        action=rec[\"action\"],
        reasoning=rec[\"reasoning\"],
        severity=rec[\"severity\"],
        confidence=rec[\"confidence\"],
    ))

    db.commit()
    db.refresh(report)

    # Alert evaluation (separate transaction-safe; uses same db session)
    try:
        evaluate_rules_for_model(db, model, report=report, perf=perf)
        db.commit()
    except Exception:
        db.rollback()

    return report
