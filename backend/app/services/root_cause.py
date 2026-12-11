from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _plain_summary(feature_results: dict[str, Any], top_features: list[dict[str, Any]], overall_score: float, status: str) -> str:
    drifted = [f for f, v in (feature_results.get(\"features\") or {}).items() if v.get(\"severity\") != \"none\"]
    if not drifted:
        return f\"No meaningful drift detected (overall score {overall_score:.2f}). Feature distributions are consistent with the baseline window.\"
    parts = [f\"Drift {status.upper()} (overall score {overall_score:.2f}). {len(drifted)} feature(s) drifted.\"]
    if top_features:
        top = top_features[0]
        parts.append(
            f\"Top contributor: '{top['feature']}' (drift score {top['drift_score']:.2f}, severity {top['severity']}).\"
        )
        if len(top_features) > 1:
            others = \", \".join(f\"{t['feature']} ({t['drift_score']:.2f})\" for t in top_features[1:3])
            parts.append(f\"Also drifting: {others}.\")
    # common causes
    high_missing = [f for f, v in (feature_results.get(\"features\") or {}).items() if (v.get(\"missing_rate\", 0) - v.get(\"baseline_missing_rate\", 0)) > 0.05]
    if high_missing:
        parts.append(f\"Missing-value spike observed in: {', '.join(high_missing[:3])}.\")
    mv = (feature_results.get(\"multivariate\") or {})
    if mv.get(\"severity\") in (\"warn\", \"critical\"):
        auc = mv.get(\"statistic\")
        if auc is not None:
            parts.append(f\"Multivariate domain classifier can separate baseline vs current (AUC {auc:.2f}), indicating joint distribution shift.\")
    parts.append(\"Recommended next step: inspect top drifting features and evaluate recent model performance on labeled data.\")
    return \" \".join(parts)


def build_root_cause(
    baseline_stats: dict[str, Any],
    current_df: pd.DataFrame,
    drift_result: dict[str, Any],
    task_type: str,
) -> dict[str, Any]:
    features = drift_result.get(\"features\", {})
    ranked: list[dict[str, Any]] = []
    for name, info in features.items():
        ranked.append({
            \"feature\": name,
            \"drift_score\": float(info.get(\"drift_score\", 0.0)),
            \"severity\": info.get(\"severity\", \"none\"),
            \"type\": info.get(\"type\"),
        })
    ranked.sort(key=lambda x: x[\"drift_score\"], reverse=True)

    # SHAP importance shift for tree models - we estimate using a simple proxy:
    # train a quick tree on current data if we have a target proxy is not available here.
    # Instead compute "importance proxy" as variance * drift_score (sensible default without model object).
    # If baseline had feature_importance, use it.
    baseline_importance = (baseline_stats or {}).get(\"feature_importance\", {})
    for item in ranked:
        fname = item[\"feature\"]
        base_imp = float(baseline_importance.get(fname, 0.0))
        # proxy: normalized drift score; weight by baseline importance when available
        item[\"baseline_importance\"] = base_imp
        item[\"importance_weighted_drift\"] = float(item[\"drift_score\"] * (1.0 + base_imp))

    ranked.sort(key=lambda x: (x[\"importance_weighted_drift\"], x[\"drift_score\"]), reverse=True)

    top = ranked[:10]
    summary = _plain_summary(drift_result, top, float(drift_result.get(\"overall_score\", 0.0)), drift_result.get(\"status\", \"none\"))
    return {
        \"top_features\": top,
        \"summary\": summary,
        \"method\": \"importance_weighted_drift (uses baseline feature_importance when provided; otherwise drift score proxy)\",
    }
