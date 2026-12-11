from __future__ import annotations

from dataclasses import asdict
from typing import Any

import numpy as np
import pandas as pd

from app.detectors.categorical import chi_square, js_categorical, psi_categorical
from app.detectors.multivariate import multivariate_domain_classifier
from app.detectors.numeric import (
    DetectorResult,
    jensen_shannon_numeric,
    ks_test,
    psi_numeric,
    wasserstein,
)


def _is_numeric_series(values: list[Any]) -> bool:
    non_null = [v for v in values if v is not None]
    if not non_null:
        return False
    numeric = sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null)
    return numeric / len(non_null) > 0.9


def summarize_numeric(values: list[float]) -> dict[str, Any]:
    arr = np.asarray([v for v in values if v is not None], dtype=float)
    if len(arr) == 0:
        return {\"count\": 0}
    return {
        \"count\": int(len(arr)),
        \"mean\": float(np.mean(arr)),
        \"std\": float(np.std(arr)),
        \"min\": float(np.min(arr)),
        \"max\": float(np.max(arr)),
        \"p05\": float(np.quantile(arr, 0.05)),
        \"p25\": float(np.quantile(arr, 0.25)),
        \"p50\": float(np.quantile(arr, 0.50)),
        \"p75\": float(np.quantile(arr, 0.75)),
        \"p95\": float(np.quantile(arr, 0.95)),
        \"missing_rate\": 0.0,  # filled by caller
        \"hist\": _histogram(arr),
    }


def _histogram(arr: np.ndarray, bins: int = 10) -> dict[str, Any]:
    counts, edges = np.histogram(arr, bins=bins)
    return {\"counts\": counts.astype(int).tolist(), \"edges\": [float(x) for x in edges]}


def summarize_categorical(values: list[Any]) -> dict[str, Any]:
    non_null = [v for v in values if v is not None]
    freqs: dict[str, int] = {}
    for v in non_null:
        k = str(v)
        freqs[k] = freqs.get(k, 0) + 1
    # keep top 50
    top = dict(sorted(freqs.items(), key=lambda kv: kv[1], reverse=True)[:50])
    return {\"count\": len(non_null), \"unique\": len(freqs), \"freqs\": top, \"missing_rate\": 0.0}


def compute_baseline_stats(df: pd.DataFrame, feature_schema: dict[str, Any] | None = None) -> dict[str, Any]:
    schema = feature_schema or {}
    features: dict[str, Any] = {}
    for col in df.columns:
        series = df[col].tolist()
        missing_rate = float(sum(1 for v in series if v is None or (isinstance(v, float) and np.isnan(v))) / max(len(series), 1))
        declared = schema.get(col, {})
        declared_type = declared.get(\"type\") if isinstance(declared, dict) else None
        is_num = declared_type in (\"float\", \"int\", \"integer\", \"number\") or (declared_type is None and _is_numeric_series(series))
        if is_num:
            clean = [float(v) for v in series if v is not None and not (isinstance(v, float) and np.isnan(v))]
            stats = summarize_numeric(clean)
            stats[\"type\"] = \"numeric\"
            stats[\"missing_rate\"] = missing_rate
            features[col] = stats
        else:
            stats = summarize_categorical(series)
            stats[\"type\"] = \"categorical\"
            stats[\"missing_rate\"] = missing_rate
            features[col] = stats

    # prediction/proba handled separately by caller
    return {
        \"sample_size\": int(len(df)),
        \"features\": features,
    }


def _baseline_to_values(feature_stat: dict[str, Any], n: int = 2000) -> list[Any]:
    \"\"\"Reconstruct approximate sample from baseline stats for comparison.\"\"\"
    ftype = feature_stat.get(\"type\")
    rng = np.random.default_rng(42)
    if ftype == \"numeric\" and \"hist\" in feature_stat:
        hist = feature_stat[\"hist\"]
        counts = np.asarray(hist.get(\"counts\", []), dtype=float)
        edges = np.asarray(hist.get(\"edges\", []), dtype=float)
        if counts.sum() <= 0 or len(edges) < 2:
            # fallback to normal from mean/std
            mean = float(feature_stat.get(\"mean\", 0.0))
            std = float(feature_stat.get(\"std\", 1.0)) or 1.0
            return rng.normal(mean, std, size=min(n, int(feature_stat.get(\"count\", n)))).tolist()
        probs = counts / counts.sum()
        # sample bins then uniform within bin
        total = min(n, int(feature_stat.get(\"count\", n)))
        bin_idx = rng.choice(len(probs), size=total, p=probs)
        samples = []
        for bi in bin_idx:
            lo, hi = edges[bi], edges[bi + 1]
            samples.append(float(rng.uniform(lo, hi)))
        return samples
    if ftype == \"categorical\" and \"freqs\" in feature_stat:
        freqs = feature_stat[\"freqs\"] or {}
        keys = list(freqs.keys())
        weights = np.array([freqs[k] for k in keys], dtype=float)
        if weights.sum() <= 0:
            return []
        probs = weights / weights.sum()
        total = min(n, int(feature_stat.get(\"count\", n)))
        choices = rng.choice(keys, size=total, p=probs)
        return choices.tolist()
    return []


def run_feature_drift(
    baseline_stats: dict[str, Any],
    current_df: pd.DataFrame,
    feature_schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    schema = feature_schema or {}
    b_features = (baseline_stats or {}).get(\"features\", {})
    results: dict[str, Any] = {}
    scores: list[float] = []

    all_features = sorted(set(b_features.keys()) | set(current_df.columns))
    for feature in all_features:
        bstat = b_features.get(feature, {})
        series = current_df[feature].tolist() if feature in current_df.columns else []
        missing_rate = float(sum(1 for v in series if v is None or (isinstance(v, float) and np.isnan(v))) / max(len(series), 1))
        b_missing = float(bstat.get(\"missing_rate\", 0.0))
        missing_delta = abs(missing_rate - b_missing)

        declared = schema.get(feature, {})
        declared_type = declared.get(\"type\") if isinstance(declared, dict) else None
        is_num = bstat.get(\"type\") == \"numeric\" or declared_type in (\"float\", \"int\", \"integer\", \"number\") or (
            declared_type is None and _is_numeric_series(series)
        )

        detector_results: list[dict[str, Any]] = []
        if is_num:
            current_vals = [float(v) for v in series if v is not None and not (isinstance(v, float) and np.isnan(v))]
            baseline_vals = _baseline_to_values(bstat, n=max(len(current_vals), 200))
            if baseline_vals and current_vals:
                for res in [
                    psi_numeric(np.array(baseline_vals), np.array(current_vals)),
                    ks_test(np.array(baseline_vals), np.array(current_vals)),
                    wasserstein(np.array(baseline_vals), np.array(current_vals)),
                    jensen_shannon_numeric(np.array(baseline_vals), np.array(current_vals)),
                ]:
                    detector_results.append(asdict(res))
        else:
            current_vals = [v for v in series if v is not None]
            baseline_vals = _baseline_to_values(bstat, n=max(len(current_vals), 200))
            if baseline_vals and current_vals:
                for res in [
                    chi_square(baseline_vals, current_vals),
                    psi_categorical(baseline_vals, current_vals),
                    js_categorical(baseline_vals, current_vals),
                ]:
                    detector_results.append(asdict(res))

        # missing rate check
        missing_sev = \"critical\" if missing_delta > 0.2 else \"warn\" if missing_delta > 0.05 else \"none\"
        detector_results.append(asdict(DetectorResult(
            \"missing_rate\",
            missing_rate,
            None,
            min(1.0, missing_delta / 0.3),
            missing_sev,
            {\"baseline_missing_rate\": b_missing, \"current_missing_rate\": missing_rate, \"delta\": missing_delta},
        )))

        # out of range (numeric only)
        if is_num and bstat.get(\"type\") == \"numeric\":
            bmin = bstat.get(\"min\")
            bmax = bstat.get(\"max\")
            if bmin is not None and bmax is not None and series:
                clean = [float(v) for v in series if v is not None and not (isinstance(v, float) and np.isnan(v))]
                if clean:
                    oor = sum(1 for v in clean if v < float(bmin) or v > float(bmax)) / len(clean)
                    oor_sev = \"critical\" if oor > 0.1 else \"warn\" if oor > 0.02 else \"none\"
                    detector_results.append(asdict(DetectorResult(
                        \"out_of_range\",
                        oor,
                        None,
                        min(1.0, oor / 0.2),
                        oor_sev,
                        {\"baseline_min\": bmin, \"baseline_max\": bmax, \"out_of_range_rate\": oor},
                    )))

        # aggregate per feature
        sev_rank = {\"none\": 0, \"warn\": 1, \"critical\": 2}
        feature_severity = max((r[\"severity\"] for r in detector_results), key=lambda s: sev_rank.get(s, 0), default=\"none\")
        # score: average of top 2 detector scores for stability
        dscores = sorted([float(r[\"score\"]) for r in detector_results], reverse=True)
        feature_score = float(np.mean(dscores[:2])) if dscores else 0.0
        if feature_score > 0:
            scores.append(feature_score)

        results[feature] = {
            \"type\": \"numeric\" if is_num else \"categorical\",
            \"severity\": feature_severity,
            \"drift_score\": round(feature_score, 4),
            \"missing_rate\": missing_rate,
            \"baseline_missing_rate\": b_missing,
            \"detectors\": detector_results,
            \"current_summary\": summarize_numeric([float(v) for v in series if isinstance(v, (int, float)) and not isinstance(v, bool)]) if is_num else summarize_categorical(series),
        }

    overall = float(np.mean(scores)) if scores else 0.0
    # Also consider max severity
    sev_rank = {\"none\": 0, \"warn\": 1, \"critical\": 2}
    max_sev = max((v[\"severity\"] for v in results.values()), key=lambda s: sev_rank.get(s, 0), default=\"none\")
    if max_sev == \"critical\": 
        overall = max(overall, 0.5)
    elif max_sev == \"warn\":
        overall = max(overall, 0.2)

    status = \"critical\" if overall >= 0.5 or max_sev == \"critical\" else \"warn\" if overall >= 0.2 or max_sev == \"warn\" else \"none\"

    return {
        \"features\": results,
        \"overall_score\": round(overall, 4),
        \"status\": status,
        \"feature_count\": len(results),
        \"drifted_features\": [k for k, v in results.items() if v[\"severity\"] != \"none\"],
    }
