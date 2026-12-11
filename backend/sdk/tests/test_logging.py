from driftguard_sdk.client import DriftGuardClient


def test_log_and_flush_batches(monkeypatch):
    calls = []

    class FakeResp:
        def raise_for_status(self):
            return None
        def json(self):
            return {\"accepted\": 2, \"duplicates\": 0, \"errors\": []}

    class FakeHttpClient:
        def __init__(self, *a, **k):
            pass
        def post(self, url, json):
            calls.append((url, json))
            return FakeResp()
        def close(self):
            pass

    monkeypatch.setattr(\"driftguard_sdk.client.httpx.Client\", FakeHttpClient)
    c = DriftGuardClient(\"http://localhost:8000\", \"dg_test\", batch_size=2, auto_flush=False)
    c.log({\"a\": 1}, prediction=1, proba=0.8, request_id=\"r1\")
    assert len(calls) == 0
    c.log({\"a\": 2}, prediction=0, proba=0.2, request_id=\"r2\")
    assert len(calls) == 1
    assert calls[0][0].endswith(\"/api/ingest/predictions\")
    assert len(calls[0][1][\"predictions\"]) == 2
    c.close()


def test_log_label(monkeypatch):
    calls = []
    class FakeResp:
        def raise_for_status(self):
            return None
        def json(self):
            return {\"accepted\": 1, \"duplicates\": 0, \"errors\": []}
    class FakeHttpClient:
        def __init__(self, *a, **k):
            pass
        def post(self, url, json):
            calls.append((url, json))
            return FakeResp()
        def close(self):
            pass
    monkeypatch.setattr(\"driftguard_sdk.client.httpx.Client\", FakeHttpClient)
    c = DriftGuardClient(\"http://localhost:8000\", \"dg_test\", auto_flush=False)
    res = c.log_label(\"r1\", 1)
    assert res[\"accepted\"] == 1
    assert calls[0][0].endswith(\"/api/ingest/labels\")
    c.close()
