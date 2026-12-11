from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import GroundTruth, MLModel, PredictionLog


def _safe_div(a: float, b: float) -> float:
    return float(a / b) if b else 0.0


def _auc(y_true: list[int], y_score: list[float]) -> float | None:
    # simple ROC AUC implementation to avoid sklearn import overhead in some envs
    try:
        from sklearn.metrics import roc_auc_score
        if len(set(y_true)) < 2:
            return None
        return float(roc_auc_score(y_true, y_score))
    except Exception:
        return None


def _f1_precision_recall(y_true: list[int], y_pred: list[int]) -> tuple[float, float, float]:
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * precision * recall, precision + recall) if (precision + recall) else 0.0
    return f1, precision, recall


def _log_loss(y_true: list[int], y_prob: list[float]) -> float:
    eps = 1e-15
    probs = np.clip(np.array(y_prob, dtype=float), eps, 1 - eps)
    yt = np.array(y_true, dtype=float)
    return float(-np.mean(yt * np.log(probs) + (1 - yt) * np.log(1 - probs)))


def _ece(y_true: list[int], y_prob: list[float], n_bins: int = 10) -> float:
    probs = np.array(y_prob, dtype=float)
    yt = np.array(y_true, dtype=float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (probs >= lo) & (probs < hi) if i < n_bins - 1 else (probs >= lo) & (probs <= hi)
        if not np.any(mask):
            continue
        acc = float(np.mean(yt[mask]))
        conf = float(np.mean(probs[mask]))
        ece += float(np.mean(mask)) * abs(acc - conf)
    return float(ece)


def compute_performance_metrics(db: Session, model: MLModel, window_start: datetime, window_end: datetime) -> dict[str, Any]:
    # Join predictions and labels on request_id within window
    preds = db.scalars(
        select(PredictionLog).where(
            PredictionLog.model_id == model.id,
            PredictionLog.ts >= window_start,
            PredictionLog.ts <= window_end,
        )
    ).all()
    if not preds:
        return {\"metrics\": {}, \"sample_size\": 0, \"decay_score\": None}

    req_ids = [p.request_id for p in preds]
    labels = db.scalars(select(GroundTruth).where(GroundTruth.model_id == model.id, GroundTruth.request_id.in_(req_ids))).all()
    label_map = {l.request_id: l.label for l in labels}

    paired = [(p, label_map[p.request_id]) for p in preds if p.request_id in label_map and p.prediction is not None]
    if len(paired) < 20:
        return {\"metrics\": {}, \"sample_size\": len(paired), \"decay_score\": None, \"reason\": \"insufficient_labeled_samples\"}

    y_pred_raw = [float(p.prediction) for p, _ in paired]
    y_true_raw = [float(y) for _, y in paired]
    metrics: dict[str, float] = {}

    if model.task_type == \"classification\":
        y_true = [int(round(v)) for v in y_true_raw]
        # derive predicted class
        y_pred = [int(round(v)) for v in y_pred_raw]
        # if probabilities available use them
        y_prob = [float(p.prediction_proba) if p.prediction_proba is not None else float(v) for (p, _), v in zip(paired, y_pred_raw)]
        # clamp probs
        y_prob = [min(1.0, max(0.0, p)) for p in y_prob]
        if len(set(y_true)) < 2:
            # can't compute AUC/logloss meaningfully
            f1, prec, rec = _f1_precision_recall(y_true, y_pred)
            metrics.update({\"f1\": f1, \"precision\": prec, \"recall\": rec})
        else:
            auc = _auc(y_true, y_prob)
            f1, prec, rec = _f1_precision_recall(y_true, y_pred)
            if auc is not None:
                metrics[\"auc\"] = auc
            metrics.update({\"f1\": f1, \"precision\": prec, \"recall\": rec, \"log_loss\": _log_loss(y_true, y_prob), \"ece\": _ece(y_true, y_prob)})
    else:
        y_true = np.array(y_true_raw, dtype=float)
        y_pred = np.array(y_pred_raw, dtype=float)
        err = y_pred - y_true
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        denom = float(np.mean(np.abs(y_true))) or 1.0
        wape = float(np.sum(np.abs(err)) / max(np.sum(np.abs(y_true)), 1e-9))
        metrics.update({\"mae\": mae, \"rmse\": rmse, \"wape\": wape})

    # Decay vs baseline: compare to baseline metrics if present
    baseline = model.baseline_stats or {}
    baseline_metrics = baseline.get(\"performance_metrics\", {})
    decay_score = None
    if baseline_metrics and metrics:
        decays = []
        for k, v in metrics.items():
            if k in baseline_metrics:
                base = float(baseline_metrics[k])
                if k in (\"auc\", \"f1\", \"precision\", \"recall\"):
                    # higher is better
                    if base > 0:
                        decays.append(max(0.0, (base - v) / base))
                else:
                    # lower is better (log_loss, ece, mae, rmse, wape)
                    if base > 0:
                        decays.append(max(0.0, (v - base) / base))
                    elif v > 0:
                        decays.append(1.0)
        if decays:
            decay_score = float(np.mean(decays))

    return {\"metrics\": metrics, \"sample_size\": len(paired), \"decay_score\": decay_score, \"baseline_metrics\": baseline_metrics}
