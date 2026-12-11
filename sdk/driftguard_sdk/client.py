from __future__ import annotations

import atexit
import threading
import time
import uuid
from typing import Any

import httpx
import numpy as np
import pandas as pd


def _to_jsonable(v: Any) -> Any:
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, (np.ndarray,)):
        return v.tolist()
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v


def _df_to_records(X: Any) -> list[dict[str, Any]]:
    if isinstance(X, pd.DataFrame):
        return [{k: _to_jsonable(v) for k, v in row.items()} for row in X.to_dict(orient=\"records\")]
    if isinstance(X, list):
        return [{k: _to_jsonable(v) for k, v in row.items()} for row in X]
    raise TypeError(\"X must be a pandas DataFrame or list of dicts\")


def _summarize_numeric(values: list[float]) -> dict[str, Any]:
    arr = np.asarray(values, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0:
        return {\"type\": \"numeric\", \"count\": 0, \"missing_rate\": 1.0}
    counts, edges = np.histogram(arr, bins=10)
    return {
        \"type\": \"numeric\",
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
        \"hist\": {\"counts\": counts.astype(int).tolist(), \"edges\": [float(x) for x in edges]},
    }


def _summarize_categorical(values: list[Any]) -> dict[str, Any]:
    freqs: dict[str, int] = {}
    for v in values:
        k = str(v)
        freqs[k] = freqs.get(k, 0) + 1
    top = dict(sorted(freqs.items(), key=lambda kv: kv[1], reverse=True)[:50])
    return {\"type\": \"categorical\", \"count\": len(values), \"unique\": len(freqs), \"freqs\": top}


def compute_baseline_stats(X: Any, feature_schema: dict[str, Any] | None = None, y_pred: Any = None) -> dict[str, Any]:
    records = _df_to_records(X)
    df = pd.DataFrame(records)
    schema = feature_schema or {}
    features: dict[str, Any] = {}
    for col in df.columns:
        series = df[col].tolist()
        non_null = [v for v in series if v is not None and not (isinstance(v, float) and np.isnan(v))]
        missing_rate = 1.0 - (len(non_null) / max(len(series), 1))
        declared = schema.get(col)
        declared_type = declared.get(\"type\") if isinstance(declared, dict) else declared
        is_num = declared_type in (\"float\", \"int\", \"integer\", \"number\") or (
            declared_type is None and len(non_null) > 0 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null)
        )
        if is_num:
            stats = _summarize_numeric([float(v) for v in non_null])
        else:
            stats = _summarize_categorical(non_null)
        stats[\"missing_rate\"] = missing_rate
        features[col] = stats

    result: dict[str, Any] = {\"sample_size\": len(df), \"features\": features}
    if y_pred is not None:
        y = list(y_pred)
        y_clean = [float(v) for v in y if v is not None]
        if y_clean:
            result[\"prediction_stats\"] = _summarize_numeric(y_clean)
    # keep a small sample for multivariate drift (bounded)
    sample_n = min(len(df), 500)
    if sample_n > 0:
        result[\"baseline_sample\"] = df.sample(n=sample_n, random_state=42).to_dict(orient=\"records\")
    return result


class DriftGuardClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        batch_size: int = 100,
        flush_interval: float = 2.0,
        timeout: float = 10.0,
        auto_flush: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip(\"/\")
        self.api_key = api_key
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self.timeout = timeout
        self.auto_flush = auto_flush
        self._buffer: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._client = httpx.Client(timeout=timeout, headers={\"X-API-Key\": api_key})
        if auto_flush:
            self._start_flusher()
        atexit.register(self.close)

    def _start_flusher(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._flush_loop, daemon=True)
        self._thread.start()

    def _flush_loop(self) -> None:
        while not self._stop.wait(self.flush_interval):
            try:
                self.flush()
            except Exception:
                pass

    def close(self) -> None:
        self._stop.set()
        try:
            self.flush()
        except Exception:
            pass
        self._client.close()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = self._client.post(f\"{self.base_url}{path}\", json=payload)
        resp.raise_for_status()
        return resp.json()

    def register_model(
        self,
        *,
        name: str | None = None,
        version: str | None = None,
        task_type: str | None = None,
        X_train: Any = None,
        y_pred_train: Any = None,
        feature_schema: dict[str, Any] | None = None,
        baseline_stats: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        \"\"\"
        Compute and upload baseline stats for the model associated with this API key.
        Note: model creation is done via dashboard/API; this registers/updates baseline.
        \"\"\"
        stats = baseline_stats or compute_baseline_stats(X_train, feature_schema=feature_schema, y_pred=y_pred_train)
        if y_pred_train is not None and \"prediction_stats\" not in stats:
            # ensure prediction stats included
            y_clean = [float(v) for v in list(y_pred_train) if v is not None]
            if y_clean:
                stats[\"prediction_stats\"] = _summarize_numeric(y_clean)
        payload = {\"stats\": stats, \"sample_size\": int(stats.get(\"sample_size\", 0))}
        return self._post(\"/api/models/sdk/register-baseline\", payload)

    def log(self, features: dict[str, Any], prediction: Any = None, proba: float | None = None, request_id: str | None = None, ts: str | None = None) -> str:
        req_id = request_id or str(uuid.uuid4())
        item = {
            \"request_id\": req_id,
            \"features\": {k: _to_jsonable(v) for k, v in features.items()},
            \"prediction\": _to_jsonable(prediction),
            \"proba\": _to_jsonable(proba),
            \"ts\": ts,
        }
        with self._lock:
            self._buffer.append(item)
            should_flush = len(self._buffer) >= self.batch_size
        if should_flush:
            self.flush()
        return req_id

    def log_batch(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        payload = {\"predictions\": rows}
        return self._post(\"/api/ingest/predictions\", payload)

    def flush(self) -> dict[str, Any] | None:
        with self._lock:
            if not self._buffer:
                return None
            batch = self._buffer[:]
            self._buffer.clear()
        return self.log_batch(batch)

    def log_label(self, request_id: str, label: Any, ts: str | None = None) -> dict[str, Any]:
        payload = {\"labels\": [{\"request_id\": request_id, \"label\": _to_jsonable(label), \"ts\": ts}]}
        return self._post(\"/api/ingest/labels\", payload)

    def log_labels(self, labels: list[dict[str, Any]]) -> dict[str, Any]:
        return self._post(\"/api/ingest/labels\", {\"labels\": labels})
