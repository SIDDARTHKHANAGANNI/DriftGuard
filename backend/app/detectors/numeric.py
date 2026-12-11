from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats


@dataclass
class DetectorResult:
    name: str
    statistic: float | None
    p_value: float | None
    score: float  # normalized 0..1 drift score
    severity: str  # none|warn|critical
    details: dict[str, Any]


def _severity(score: float, warn: float, crit: float) -> str:
    if score >= crit:
        return \"critical\"
    if score >= warn:
        return \"warn\"
    return \"none\"


def _safe_sample(x: list[float] | np.ndarray, max_n: int = 5000) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) > max_n:
        rng = np.random.default_rng(42)
        arr = rng.choice(arr, size=max_n, replace=False)
    return arr


def psi_numeric(baseline: np.ndarray, current: np.ndarray, bins: int = 10) -> DetectorResult:
    b = _safe_sample(baseline)
    c = _safe_sample(current)
    if len(b) < 5 or len(c) < 5:
        return DetectorResult(\"psi\", None, None, 0.0, \"none\", {\"reason\": \"insufficient_data\"})
    try:
        quantiles = np.linspace(0, 1, bins + 1)
        breakpoints = np.unique(np.quantile(b, quantiles))
        if len(breakpoints) < 3:
            breakpoints = np.linspace(min(b.min(), c.min()), max(b.max(), c.max()) + 1e-9, bins + 1)
        b_counts, _ = np.histogram(b, bins=breakpoints)
        c_counts, _ = np.histogram(c, bins=breakpoints)
        b_pct = np.clip(b_counts / max(b_counts.sum(), 1), 1e-6, 1)
        c_pct = np.clip(c_counts / max(c_counts.sum(), 1), 1e-6, 1)
        value = float(np.sum((c_pct - b_pct) * np.log(c_pct / b_pct)))
    except Exception as e:
        return DetectorResult(\"psi\", None, None, 0.0, \"none\", {\"error\": str(e)})
    # Common thresholds: <0.1 no drift, 0.1-0.2 moderate, >0.2 significant
    score = min(1.0, value / 0.4)
    return DetectorResult(\"psi\", value, None, score, _severity(value, 0.1, 0.2), {\"bins\": int(len(b_counts))})


def ks_test(baseline: np.ndarray, current: np.ndarray) -> DetectorResult:
    b = _safe_sample(baseline)
    c = _safe_sample(current)
    if len(b) < 5 or len(c) < 5:
        return DetectorResult(\"ks\", None, None, 0.0, \"none\", {\"reason\": \"insufficient_data\"})
    stat, p = stats.ks_2samp(b, c)
    stat_f, p_f = float(stat), float(p)
    # score based on statistic (0..1) and p-value
    score = min(1.0, stat_f)
    sev = \"critical\" if (p_f < 0.01 and stat_f > 0.2) else \"warn\" if (p_f < 0.05 and stat_f > 0.1) else \"none\"
    return DetectorResult(\"ks\", stat_f, p_f, score, sev, {})


def wasserstein(baseline: np.ndarray, current: np.ndarray) -> DetectorResult:
    b = _safe_sample(baseline)
    c = _safe_sample(current)
    if len(b) < 5 or len(c) < 5:
        return DetectorResult(\"wasserstein\", None, None, 0.0, \"none\", {\"reason\": \"insufficient_data\"})
    dist = float(stats.wasserstein_distance(b, c))
    # Normalize by baseline range/IQR to make score comparable
    denom = float(np.percentile(b, 95) - np.percentile(b, 5))
    if denom <= 1e-9:
        denom = float(np.std(b)) or 1.0
    norm = dist / denom
    score = min(1.0, norm / 1.0)  # >=1.0 normalized distance is severe
    sev = _severity(norm, 0.1, 0.3)
    return DetectorResult(\"wasserstein\", dist, None, score, sev, {\"normalized\": norm, \"denom\": denom})


def jensen_shannon_numeric(baseline: np.ndarray, current: np.ndarray, bins: int = 10) -> DetectorResult:
    b = _safe_sample(baseline)
    c = _safe_sample(current)
    if len(b) < 5 or len(c) < 5:
        return DetectorResult(\"jensen_shannon\", None, None, 0.0, \"none\", {\"reason\": \"insufficient_data\"})
    try:
        quantiles = np.linspace(0, 1, bins + 1)
        breakpoints = np.unique(np.quantile(b, quantiles))
        if len(breakpoints) < 3:
            breakpoints = np.linspace(min(b.min(), c.min()), max(b.max(), c.max()) + 1e-9, bins + 1)
        b_counts, _ = np.histogram(b, bins=breakpoints)
        c_counts, _ = np.histogram(c, bins=breakpoints)
        b_pct = np.clip(b_counts / max(b_counts.sum(), 1), 1e-6, 1)
        c_pct = np.clip(c_counts / max(c_counts.sum(), 1), 1e-6, 1)
        b_pct = b_pct / b_pct.sum()
        c_pct = c_pct / c_pct.sum()
        m = 0.5 * (b_pct + c_pct)
        js = 0.5 * (stats.entropy(b_pct, m) + stats.entropy(c_pct, m))
        js = float(np.sqrt(max(js, 0.0)))  # distance form [0,1]
    except Exception as e:
        return DetectorResult(\"jensen_shannon\", None, None, 0.0, \"none\", {\"error\": str(e)})
    score = min(1.0, js / 0.3)
    sev = _severity(js, 0.1, 0.2)
    return DetectorResult(\"jensen_shannon\", js, None, score, sev, {})
