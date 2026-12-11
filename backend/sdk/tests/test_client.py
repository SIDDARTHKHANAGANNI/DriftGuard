from driftguard_sdk.client import compute_baseline_stats


def test_compute_baseline_stats_numeric_and_categorical():
    X = [
        {\"age\": 20, \"income\": 100.0, \"country\": \"US\"},
        {\"age\": 30, \"income\": 200.0, \"country\": \"US\"},
        {\"age\": 40, \"income\": 150.0, \"country\": \"CA\"},
        {\"age\": 50, \"income\": 300.0, \"country\": \"US\"},
    ]
    stats = compute_baseline_stats(X, y_pred=[0, 1, 0, 1])
    assert stats[\"sample_size\"] == 4
    assert \"features\" in stats
    assert stats[\"features\"][\"age\"][\"type\"] == \"numeric\"
    assert stats[\"features\"][\"country\"][\"type\"] == \"categorical\"
    assert \"hist\" in stats[\"features\"][\"income\"]
    assert \"prediction_stats\" in stats
    assert stats[\"prediction_stats\"][\"count\"] == 4
