import numpy as np

from app.detectors.numeric import psi_numeric, ks_test, wasserstein, jensen_shannon_numeric
from app.detectors.categorical import chi_square, psi_categorical, js_categorical


def test_numeric_no_drift_same_distribution():
    rng = np.random.default_rng(0)
    base = rng.normal(0, 1, 1000)
    cur = rng.normal(0, 1, 1000)
    assert psi_numeric(base, cur).severity == \"none\"
    assert ks_test(base, cur).severity in (\"none\", \"warn\")  # allow mild stochasticity
    assert wasserstein(base, cur).severity == \"none\"
    assert jensen_shannon_numeric(base, cur).severity == \"none\"


def test_numeric_detects_mean_shift():
    rng = np.random.default_rng(1)
    base = rng.normal(0, 1, 1000)
    cur = rng.normal(3, 1, 1000)  # strong shift
    assert psi_numeric(base, cur).severity in (\"warn\", \"critical\")
    assert ks_test(base, cur).severity == \"critical\"
    assert wasserstein(base, cur).severity in (\"warn\", \"critical\")
    assert jensen_shannon_numeric(base, cur).severity in (\"warn\", \"critical\")


def test_categorical_no_drift():
    base = [\"a\"] * 500 + [\"b\"] * 300 + [\"c\"] * 200
    cur = [\"a\"] * 510 + [\"b\"] * 290 + [\"c\"] * 200
    assert chi_square(base, cur).severity == \"none\"
    assert psi_categorical(base, cur).severity == \"none\"
    assert js_categorical(base, cur).severity == \"none\"


def test_categorical_detects_shift():
    base = [\"a\"] * 700 + [\"b\"] * 200 + [\"c\"] * 100
    cur = [\"a\"] * 100 + [\"b\"] * 200 + [\"c\"] * 700
    assert chi_square(base, cur).severity in (\"warn\", \"critical\")
    assert psi_categorical(base, cur).severity in (\"warn\", \"critical\")
    assert js_categorical(base, cur).severity in (\"warn\", \"critical\")


def test_small_sample_safe():
    base = np.array([1.0, 2.0])
    cur = np.array([1.0])
    res = psi_numeric(base, cur)
    assert res.severity == \"none\"
    assert res.details.get(\"reason\") == \"insufficient_data\"
