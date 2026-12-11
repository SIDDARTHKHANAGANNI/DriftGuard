from app.services.recommendation import build_recommendation


def test_recommendation_retrain_on_critical_drift_and_decay():
    rec = build_recommendation(
        drift_status=\"critical\",
        drift_score=0.7,
        drift_result={\"drifted_features\": [\"a\", \"b\", \"c\"]},
        perf={\"metrics\": {\"auc\": 0.7}, \"decay_score\": 0.2, \"sample_size\": 200},
        sample_size=500,
    )
    assert rec[\"action\"] == \"retrain\"
    assert rec[\"severity\"] == \"critical\"


def test_recommendation_monitor_when_stable():
    rec = build_recommendation(
        drift_status=\"none\",
        drift_score=0.01,
        drift_result={\"drifted_features\": []},
        perf={\"metrics\": {\"auc\": 0.9}, \"decay_score\": 0.01, \"sample_size\": 200},
        sample_size=500,
    )
    assert rec[\"action\"] == \"monitor\"


def test_recommendation_investigate_on_moderate_drift_small_sample():
    rec = build_recommendation(
        drift_status=\"critical\",
        drift_score=0.6,
        drift_result={\"drifted_features\": [\"a\"]},
        perf={\"metrics\": {}, \"decay_score\": None, \"sample_size\": 0},
        sample_size=40,  # too small to retrain confidently
    )
    assert rec[\"action\"] in (\"investigate\", \"monitor\")
