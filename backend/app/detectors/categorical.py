from __future__ import annotations

from typing import Any

import numpy as np
from scipy import stats

from app.detectors.numeric import DetectorResult, _severity


def _freqs(values: list[Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        k = "<null>" if v is None else str(v)
        out[k] = out.get(k, 0) + 1
    return out


def _align(b: dict[str, int], c: dict[str, int]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    keys = sorted(set(b) | set(c))
    b_arr = np.array([b.get(k, 0) for k in keys], dtype=float)
    c_arr = np.array([c.get(k, 0) for k in keys], dtype=float)
    return b_arr, c_arr, keys


def chi_square(baseline: list[Any], current: list[Any]) -> DetectorResult:
    b_freq = _freqs(baseline)
    c_freq = _freqs(current)
    b, c, keys = _align(b_freq, c_freq)
    if b.sum() < 5 or c.sum() < 5 or len(keys) < 2:
        return DetectorResult("chi_square", None, None, 0.0, "none", {"reason": "insufficient_data"})
    # scale baseline expected to current total
    b_pct = b / b.sum()
    expected = b_pct * c.sum()
    # avoid zeros / near-zeros in expected; fold them into a small epsilon bucket safely
    mask = expected > 1e-9
    if mask.sum() < 2:
        return DetectorResult("chi_square", None, None, 0.0, "none", {"reason": "insufficient_categories"})
    f_obs = c[mask].astype(float)
    f_exp = expected[mask].astype(float)
    # ensure sums match exactly (scipy is strict)
    f_exp = f_exp * (f_obs.sum() / f_exp.sum())
    stat, p = stats.chisquare(f_obs=f_obs, f_exp=f_exp)
    stat_f, p_f = float(stat), float(p)
    # normalize by sample size for a comparable score
    norm = stat_f / max(c.sum(), 1)
    score = min(1.0, norm / 0.5)
    sev = "critical" if (p_f < 0.01 and norm > 0.2) else "warn" if (p_f < 0.05 and norm > 0.05) else "none"
    return DetectorResult("chi_square", stat_f, p_f, score, sev, {"categories": int(mask.sum())})


def psi_categorical(baseline: list[Any], current: list[Any]) -> DetectorResult:
    b_freq = _freqs(baseline)
    c_freq = _freqs(current)
    b, c, keys = _align(b_freq, c_freq)
    if b.sum() < 5 or c.sum() < 5:
        return DetectorResult("psi", None, None, 0.0, "none", {"reason": "insufficient_data"})
    b_pct = np.clip(b / b.sum(), 1e-6, 1)
    c_pct = np.clip(c / c.sum(), 1e-6, 1)
    value = float(np.sum((c_pct - b_pct) * np.log(c_pct / b_pct)))
    score = min(1.0, value / 0.4)
    return DetectorResult("psi", value, None, score, _severity(value, 0.1, 0.2), {"categories": len(keys)})


def js_categorical(baseline: list[Any], current: list[Any]) -> DetectorResult:
    b_freq = _freqs(baseline)
    c_freq = _freqs(current)
    b, c, keys = _align(b_freq, c_freq)
    if b.sum() < 5 or c.sum() < 5:
        return DetectorResult("jensen_shannon", None, None, 0.0, "none", {"reason": "insufficient_data"})
    b_pct = np.clip(b / b.sum(), 1e-6, 1)
    c_pct = np.clip(c / c.sum(), 1e-6, 1)
    b_pct = b_pct / b_pct.sum()
    c_pct = c_pct / c_pct.sum()
    m = 0.5 * (b_pct + c_pct)
    js = float(np.sqrt(max(0.5 * (stats.entropy(b_pct, m) + stats.entropy(c_pct, m)), 0.0)))
    score = min(1.0, js / 0.3)
    return DetectorResult("jensen_shannon", js, None, score, _severity(js, 0.1, 0.2), {"categories": len(keys)})
