from __future__ import annotations

import argparse
import os
import random
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import numpy as np
import pandas as pd
from sklearn.datasets import fetch_california_housing, load_breast_cancer, make_classification
from sklearn.ensemble import GradientBoostingClassifier, RandomForestRegressor
from sklearn.model_selection import train_test_split

# Allow running as module from backend container or locally
try:
    from driftguard_sdk.client import DriftGuardClient, compute_baseline_stats
except Exception:  # pragma: no cover
    # local path fallback
    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).resolve().parents[2] / \"sdk\"))
    from driftguard_sdk.client import DriftGuardClient, compute_baseline_stats  # type: ignore


API_DEFAULT = os.getenv(\"API_BASE_URL\", \"http://localhost:8000\")
DEMO_EMAIL = os.getenv(\"DEMO_USER_EMAIL\", \"demo@driftguard.dev\")
DEMO_PASSWORD = os.getenv(\"DEMO_USER_PASSWORD\", \"demo12345\")


@dataclass
class DemoModel:
    name: str
    version: str
    task_type: str
    df: pd.DataFrame
    target: str
    model: Any
    feature_schema: dict[str, Any]


def _login_or_register(base_url: str) -> str:
    with httpx.Client(timeout=20.0) as c:
        r = c.post(f\"{base_url}/api/auth/login\", json={\"email\": DEMO_EMAIL, \"password\": DEMO_PASSWORD})
        if r.status_code != 200:
            r = c.post(f\"{base_url}/api/auth/register\", json={\"email\": DEMO_EMAIL, \"password\": DEMO_PASSWORD, \"workspace_name\": \"Demo Workspace\"})
            r.raise_for_status()
        token = r.json()[\"access_token\"]
        return token


def _create_model(base_url: str, token: str, payload: dict[str, Any]) -> dict[str, Any]:
    headers = {\"Authorization\": f\"Bearer {token}\"}
    with httpx.Client(timeout=30.0) as c:
        # reuse existing if present
        models = c.get(f\"{base_url}/api/models\", headers=headers)
        models.raise_for_status()
        for m in models.json():
            if m[\"name\"] == payload[\"name\"] and m[\"version\"] == payload[\"version\"]:
                # can't recover api key; create a new version suffix
                payload = {**payload, \"version\": payload[\"version\"] + \"-\" + uuid.uuid4().hex[:4]}
                break
        r = c.post(f\"{base_url}/api/models\", json=payload, headers=headers)
        r.raise_for_status()
        return r.json()


def build_demo_models() -> list[DemoModel]:
    models: list[DemoModel] = []

    # 1. Regression - California housing
    cal = fetch_california_housing(as_frame=True)
    df = cal.frame.copy()
    target = \"MedHouseVal\"
    X = df.drop(columns=[target])
    y = df[target]
    X_train, _, y_train, _ = train_test_split(X, y, test_size=0.3, random_state=42)
    reg = RandomForestRegressor(n_estimators=60, random_state=42, n_jobs=-1)
    reg.fit(X_train, y_train)
    schema = {col: {\"type\": \"float\", \"required\": True} for col in X.columns}
    models.append(DemoModel(\"california-housing\", \"1\", \"regression\", df, target, reg, schema))

    # 2. Classification - breast cancer
    bc = load_breast_cancer(as_frame=True)
    df2 = bc.frame.copy()
    target2 = \"target\"
    X2 = df2.drop(columns=[target2])
    y2 = df2[target2]
    X2_train, _, y2_train, _ = train_test_split(X2, y2, test_size=0.3, random_state=42, stratify=y2)
    clf = GradientBoostingClassifier(random_state=42)
    clf.fit(X2_train, y2_train)
    schema2 = {col: {\"type\": \"float\", \"required\": True} for col in X2.columns}
    models.append(DemoModel(\"breast-cancer\", \"1\", \"classification\", df2, target2, clf, schema2))

    # 3. Synthetic fraud (classification)
    Xs, ys = make_classification(n_samples=5000, n_features=8, n_informative=5, n_redundant=1, weights=[0.9, 0.1], random_state=42)
    cols = [f\"f{i}\" for i in range(Xs.shape[1])]
    df3 = pd.DataFrame(Xs, columns=cols)
    df3[\"is_fraud\"] = ys
    # add a categorical feature
    rng = np.random.default_rng(42)
    df3[\"channel\"] = rng.choice([\"web\", \"mobile\", \"pos\"], size=len(df3), p=[0.5, 0.35, 0.15])
    target3 = \"is_fraud\"
    X3 = df3.drop(columns=[target3])
    y3 = df3[target3]
    X3_train, _, y3_train, _ = train_test_split(X3, y3, test_size=0.3, random_state=42, stratify=y3)
    # encode channel for model
    X3_train_enc = X3_train.copy()
    X3_train_enc[\"channel\"] = X3_train_enc[\"channel\"].map({\"web\": 0, \"mobile\": 1, \"pos\": 2}).astype(float)
    clf2 = GradientBoostingClassifier(random_state=42)
    clf2.fit(X3_train_enc, y3_train)
    schema3 = {c: {\"type\": \"float\", \"required\": True} for c in cols}
    schema3[\"channel\"] = {\"type\": \"category\", \"required\": True}
    models.append(DemoModel(\"fraud-detection\", \"1\", \"classification\", df3, target3, clf2, schema3))

    return models


def _encode_for_model(dm: DemoModel, X: pd.DataFrame) -> pd.DataFrame:
    X = X.copy()
    if dm.name == \"fraud-detection\" and \"channel\" in X.columns:
        X[\"channel\"] = X[\"channel\"].map({\"web\": 0, \"mobile\": 1, \"pos\": 2}).fillna(0).astype(float)
    return X


def _predict(dm: DemoModel, row: dict[str, Any]) -> tuple[Any, float | None]:
    X = pd.DataFrame([row])
    Xenc = _encode_for_model(dm, X[dm.model.feature_names_in_]) if hasattr(dm.model, 'feature_names_in_') else _encode_for_model(dm, X)
    pred = dm.model.predict(Xenc)[0]
    proba = None
    if hasattr(dm.model, \"predict_proba\"):
        p = dm.model.predict_proba(Xenc)[0]
        proba = float(p[1]) if len(p) > 1 else float(p[0])
    return _to_py(pred), proba


def _to_py(v: Any) -> Any:
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


def _apply_scenario(dm: DemoModel, row: dict[str, Any], scenario: str, step: int, total: int) -> dict[str, Any]:
    out = dict(row)
    rng = np.random.default_rng(step + hash(dm.name) % 10000)
    progress = step / max(total, 1)

    if scenario == \"sudden_drift\" and progress > 0.5:
        # shift numeric features sharply
        for k, v in out.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = float(v) + float(rng.normal(3.0, 1.0)) * (abs(float(v)) * 0.5 + 1)
    elif scenario == \"gradual_drift\":
        scale = progress * 2.0
        for k, v in out.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = float(v) + float(rng.normal(scale, 0.2 + progress)) * (abs(float(v)) * 0.2 + 0.5)
    elif scenario == \"covariate_shift\":
        # bias toward one region of feature space
        if progress > 0.3:
            keys = [k for k, v in out.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
            for k in keys[: max(1, len(keys)//2)]:
                out[k] = float(out[k]) * 1.5 + 2.0
    elif scenario == \"missing_spike\" and progress > 0.4:
        keys = [k for k in out.keys() if k != dm.target]
        for k in keys[: max(1, len(keys)//3)]:
            if rng.random() < 0.5:
                out[k] = None
    elif scenario == \"concept_drift\" and progress > 0.5:
        # we'll flip labels later; keep features same
        pass
    elif scenario == \"label_shift\":
        # handled at label logging time
        pass
    return out


def run_scenario(base_url: str, scenario: str, n: int = 400, sleep_s: float = 0.0) -> None:
    token = _login_or_register(base_url)
    demo_models = build_demo_models()
    print(f\"Logged in. Running scenario={scenario} for {len(demo_models)} models ({n} events each)\")

    for dm in demo_models:
        # Create model via API
        # Build baseline from first 30% of data (clean)
        baseline_df = dm.df.drop(columns=[dm.target]).sample(n=min(500, len(dm.df)//2), random_state=42)
        baseline_X = baseline_df
        baseline_preds = []
        for _, row in baseline_X.iterrows():
            rowd = row.to_dict()
            pred, _ = _predict(dm, rowd)
            baseline_preds.append(pred)
        baseline_stats = compute_baseline_stats(baseline_X.to_dict(orient=\"records\"), feature_schema=dm.feature_schema, y_pred=baseline_preds)
        # add simple feature importance proxy
        if hasattr(dm.model, \"feature_importances_\") and hasattr(dm.model, \"feature_names_in_\"):
            baseline_stats[\"feature_importance\"] = {k: float(v) for k, v in zip(dm.model.feature_names_in_, dm.model.feature_importances_)}

        model_payload = {
            \"name\": dm.name,
            \"version\": dm.version,
            \"task_type\": dm.task_type,
            \"feature_schema\": dm.feature_schema,
            \"baseline_stats\": baseline_stats,
            \"window_size\": 200,
            \"check_interval_minutes\": 1,
        }
        created = _create_model(base_url, token, model_payload)
        api_key = created[\"api_key\"]
        model_id = created[\"id\"]
        print(f\"Created model {dm.name} ({dm.task_type}) id={model_id} key={created['api_key_prefix']}...\")

        client = DriftGuardClient(base_url, api_key, batch_size=50, auto_flush=False)

        # send baseline as explicit register too (idempotent / ensures sample stored)
        client.register_model(baseline_stats=baseline_stats)

        # stream events
        stream_df = dm.df.sample(n=min(n, len(dm.df)), random_state=7).reset_index(drop=True)
        label_buffer: list[dict[str, Any]] = []
        for i, row in stream_df.iterrows():
            features = row.drop(labels=[dm.target]).to_dict()
            features = _apply_scenario(dm, features, scenario, i, len(stream_df))
            # make JSON-safe
            clean_features = {}
            for k, v in features.items():
                if v is None or (isinstance(v, float) and np.isnan(v)):
                    clean_features[k] = None
                elif isinstance(v, (np.integer,)):
                    clean_features[k] = int(v)
                elif isinstance(v, (np.floating,)):
                    clean_features[k] = float(v)
                else:
                    clean_features[k] = v

            pred, proba = _predict(dm, {k: (0 if v is None else v) for k, v in clean_features.items()})
            req_id = client.log(clean_features, prediction=pred, proba=proba)

            true_label = row[dm.target]
            # concept drift: flip labels after midpoint
            if scenario == \"concept_drift\" and i > len(stream_df) / 2:
                if dm.task_type == \"classification\":
                    true_label = 1 - int(true_label)
                else:
                    true_label = float(true_label) + 5.0
            # label shift: bias labels upward after midpoint
            if scenario == \"label_shift\" and i > len(stream_df) / 2:
                if dm.task_type == \"classification\":
                    true_label = 1  # skew to positive
                else:
                    true_label = float(true_label) * 1.5

            label_buffer.append({\"request_id\": req_id, \"label\": _to_py(true_label)})
            if len(label_buffer) >= 50:
                client.log_labels(label_buffer)
                label_buffer = []
            if sleep_s:
                time.sleep(sleep_s)

        client.flush()
        if label_buffer:
            client.log_labels(label_buffer)
        client.close()
        print(f\"  streamed {len(stream_df)} events for {dm.name}\")

        # trigger an immediate check via API for responsiveness
        with httpx.Client(timeout=60.0) as c:
            r = c.post(f\"{base_url}/api/models/{model_id}/check\", headers={\"Authorization\": f\"Bearer {token}\"})
            if r.status_code == 200:
                rep = r.json()
                print(f\"  drift check: status={rep['status']} score={rep['overall_score']} \")
            else:
                print(f\"  drift check skipped/status {r.status_code}: {r.text[:200]}\")

    print(\"Scenario complete.\")


def main() -> None:
    parser = argparse.ArgumentParser(description=\"DriftGuard simulator\")
    sub = parser.add_subparsers(dest=\"cmd\")
    runp = sub.add_parser(\"run\", help=\"Run a drift scenario\")
    runp.add_argument(\"--scenario\", default=\"sudden_drift\", choices=[
        \"sudden_drift\", \"gradual_drift\", \"covariate_shift\", \"missing_spike\", \"concept_drift\", \"label_shift\"
    ])
    runp.add_argument(\"--base-url\", default=API_DEFAULT)
    runp.add_argument(\"--n\", type=int, default=400)
    runp.add_argument(\"--sleep\", type=float, default=0.0)
    args = parser.parse_args()

    if args.cmd == \"run\":
        run_scenario(args.base_url, args.scenario, n=args.n, sleep_s=args.sleep)
    else:
        parser.print_help()


if __name__ == \"__main__\":
    main()
