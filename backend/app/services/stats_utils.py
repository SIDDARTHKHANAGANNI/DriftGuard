from __future__ import annotations

import numpy as np


def bootstrap_ci(values: list[float], stat_fn=np.mean, n_boot: int = 200, ci: float = 0.95, seed: int = 42) -> tuple[float, float]:
    if len(values) < 2:
        m = float(values[0]) if values else 0.0
        return (m, m)
    rng = np.random.default_rng(seed)
    arr = np.array(values, dtype=float)
    stats = []
    n = len(arr)
    for _ in range(n_boot):
        sample = rng.choice(arr, size=n, replace=True)
        stats.append(float(stat_fn(sample)))
    alpha = (1 - ci) / 2
    lo = float(np.quantile(stats, alpha))
    hi = float(np.quantile(stats, 1 - alpha))
    return (lo, hi)
