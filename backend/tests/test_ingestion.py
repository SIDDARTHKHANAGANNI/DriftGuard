from tests.conftest import client


def _auth_header():
    r = client.post(\"/api/auth/register\", json={\"email\": \"ingest@example.com\", \"password\": \"password123\", \"workspace_name\": \"W\"})
    token = r.json()[\"access_token\"]
    return {\"Authorization\": f\"Bearer {token}\"}


def test_model_create_ingest_and_drift_check():
    headers = _auth_header()
    # create model
    payload = {
        \"name\": \"test-model\",
        \"version\": \"1\",
        \"task_type\": \"classification\",
        \"feature_schema\": {\"age\": {\"type\": \"float\", \"required\": True}, \"country\": {\"type\": \"category\", \"required\": True}},
        \"baseline_stats\": {},
        \"window_size\": 50,
        \"check_interval_minutes\": 1,
    }
    r = client.post(\"/api/models\", json=payload, headers=headers)
    assert r.status_code == 200, r.text
    model = r.json()
    api_key = model[\"api_key\"]
    model_id = model[\"id\"]

    # register baseline
    baseline = {
        \"stats\": {
            \"sample_size\": 200,
            \"features\": {
                \"age\": {\"type\": \"numeric\", \"count\": 200, \"mean\": 30, \"std\": 5, \"min\": 18, \"max\": 60, \"p05\": 20, \"p25\": 25, \"p50\": 30, \"p75\": 35, \"p95\": 45,
                         \"hist\": {\"counts\": [10,20,40,50,40,20,10,5,3,2], \"edges\": [18,22.2,26.4,30.6,34.8,39,43.2,47.4,51.6,55.8,60]}, \"missing_rate\": 0.0},
                \"country\": {\"type\": \"categorical\", \"count\": 200, \"unique\": 2, \"freqs\": {\"US\": 140, \"CA\": 60}, \"missing_rate\": 0.0}
            }
        },
        \"sample_size\": 200
    }
    r = client.post(\"/api/models/sdk/register-baseline\", json=baseline, headers={\"X-API-Key\": api_key})
    assert r.status_code == 200, r.text

    # ingest predictions (with drift on age)
    preds = []
    for i in range(60):
        preds.append({\"request_id\": f\"r{i}\", \"features\": {\"age\": 55 + i*0.1, \"country\": \"MX\"}, \"prediction\": 1, \"proba\": 0.9})
    r = client.post(\"/api/ingest/predictions\", json={\"predictions\": preds}, headers={\"X-API-Key\": api_key})
    assert r.status_code == 200, r.text
    assert r.json()[\"accepted\"] == 60

    # trigger check
    r = client.post(f\"/api/models/{model_id}/check\", headers=headers)
    assert r.status_code == 200, r.text
    report = r.json()
    assert report[\"status\"] in (\"warn\", \"critical\")
    assert report[\"overall_score\"] > 0.1
    assert \"feature_results\" in report
