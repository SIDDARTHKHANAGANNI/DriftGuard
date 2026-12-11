from __future__ import annotations

from typing import Any


def build_recommendation(
    *,
    drift_status: str,
    drift_score: float,
    drift_result: dict[str, Any],
    perf: dict[str, Any],
    sample_size: int,
) -> dict[str, Any]:
    drifted = drift_result.get(\"drifted_features\", [])
    n_drifted = len(drifted)
    decay = perf.get(\"decay_score\")
    labeled = int(perf.get(\"sample_size\", 0))
    has_perf = bool(perf.get(\"metrics\"))

    reasons: list[str] = []
    severity = \"none\"
    action = \"monitor\"
    confidence = 0.6

    # Rules (sensible defaults, documented in README)
    if drift_status == \"critical\" or drift_score >= 0.5:
        reasons.append(f\"Critical data drift detected (score {drift_score:.2f}, {n_drifted} drifted features).\")
        severity = \"critical\"
        action = \"retrain\"
        confidence = 0.75
    elif drift_status == \"warn\" or drift_score >= 0.2:
        reasons.append(f\"Moderate data drift detected (score {drift_score:.2f}, {n_drifted} drifted features).\")
        severity = \"warn\"
        action = \"investigate\"
        confidence = 0.65

    if decay is not None:
        if decay >= 0.15:
            reasons.append(f\"Performance decay observed vs baseline ({decay*100:.1f}% average degradation).\" )
            severity = \"critical\" if decay >= 0.3 else max(severity, \"warn\", key=lambda s: {\"none\":0,\"warn\":1,\"critical\":2}[s])
            if decay >= 0.3:
                action = \"retrain\"
            elif action == \"monitor\":
                action = \"investigate\"
            confidence = max(confidence, 0.8 if labeled >= 100 else 0.6)
        elif decay >= 0.05:
            reasons.append(f\"Mild performance decay observed ({decay*100:.1f}%).\" )
            if action == \"monitor\":
                action = \"investigate\"
            severity = max(severity, \"warn\", key=lambda s: {\"none\":0,\"warn\":1,\"critical\":2}[s])
        else:
            reasons.append(\"Performance is stable relative to baseline.\")

    if not has_perf:
        reasons.append(\"No recent labeled performance data available; recommendation is based on drift signals only.\" )
        confidence = min(confidence, 0.7)

    if sample_size < 100:
        reasons.append(f\"Current window is small ({sample_size} samples); collect more data before retraining.\" )
        if action == \"retrain\":
            action = \"investigate\"
        confidence = min(confidence, 0.55)

    # Combine: strong drift + strong decay => retrain with high confidence
    if decay is not None and decay >= 0.15 and drift_score >= 0.3 and labeled >= 50:
        action = \"retrain\"
        severity = \"critical\"
        confidence = max(confidence, 0.85)
        reasons.append(\"Drift and performance decay are aligned; retraining is recommended.\")

    if not reasons:
        reasons.append(\"No drift or decay signals detected. Continue monitoring.\")

    return {
        \"action\": action,
        \"reasoning\": \" \".join(reasons),
        \"severity\": severity,
        \"confidence\": round(confidence, 2),
    }
