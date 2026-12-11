from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from app.detectors.numeric import DetectorResult, _severity


def multivariate_domain_classifier(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    max_rows: int = 5000,
) -> DetectorResult:
    """
    Train a classifier to distinguish baseline (0) from current (1).
    AUC near 0.5 means indistinguishable (no drift). Higher means drift.
    """
    if len(baseline_df) < 30 or len(current_df) < 30:
        return DetectorResult("domain_classifier_auc", None, None, 0.0, "none", {"reason": "insufficient_data"})

    b = baseline_df.copy()
    c = current_df.copy()
    cols = [col for col in b.columns if col in c.columns]
    if not cols:
        return DetectorResult("domain_classifier_auc", None, None, 0.0, "none", {"reason": "no_common_columns"})
    b = b[cols]
    c = c[cols]

    if len(b) > max_rows:
        b = b.sample(n=max_rows, random_state=42)
    if len(c) > max_rows:
        c = c.sample(n=max_rows, random_state=42)

    b["__target__"] = 0
    c["__target__"] = 1
    df = pd.concat([b, c], axis=0, ignore_index=True)

    X = df.drop(columns=["__target__"])
    for col in X.columns:
        if X[col].dtype == object or str(X[col].dtype).startswith("category") or str(X[col].dtype) == "bool":
            X[col] = X[col].astype("category").cat.codes
        else:
            X[col] = pd.to_numeric(X[col], errors="coerce")
    X = X.fillna(-999999.0)
    y = df["__target__"].astype(int).values

    nunique = X.nunique()
    X = X.loc[:, nunique > 1]
    if X.shape[1] == 0:
        return DetectorResult("domain_classifier_auc", None, None, 0.0, "none", {"reason": "no_informative_columns"})

    try:
        X_train, X_test, y_train, y_test = train_test_split(
            X.values, y, test_size=0.3, random_state=42, stratify=y
        )
        if len(np.unique(y_train)) < 2 or len(np.unique(y_test)) < 2:
            return DetectorResult("domain_classifier_auc", None, None, 0.0, "none", {"reason": "single_class_split"})
        clf = LogisticRegression(max_iter=500, random_state=42)
        clf.fit(X_train, y_train)
        probs = clf.predict_proba(X_test)[:, 1]
        auc = float(roc_auc_score(y_test, probs))
    except Exception as e:
        return DetectorResult("domain_classifier_auc", None, None, 0.0, "none", {"error": str(e)})

    drift_score = max(0.0, (auc - 0.5) * 2)
    sev = _severity(drift_score, 0.2, 0.4)
    return DetectorResult(
        "domain_classifier_auc",
        auc,
        None,
        min(1.0, drift_score),
        sev,
        {"n_baseline": len(b), "n_current": len(c), "n_features": int(X.shape[1])},
    )
