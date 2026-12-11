import json
from pathlib import Path

import numpy as np

from app.detectors.numeric import psi_numeric, ks_test
from app.detectors.categorical import chi_square


def test_eval_scenarios_smoke(tmp_path: Path):
    # Simulate evaluation logic: drifted numeric should be detected, same dist should not.
    rng = np.random.default_rng(42)
    base = rng.normal(0, 1, 1000)
    same = rng.normal(0, 1, 1000)
    shifted = rng.normal(2, 1.2, 1000)

    same_res = ks_test(base, same)
    shift_res = ks_test(base, shifted)
    psi_same = psi_numeric(base, same)
    psi_shift = psi_numeric(base, shifted)

    assert same_res.severity != \"critical\"
    assert shift_res.severity == \"critical\"
    assert psi_same.score < 0.2
    assert psi_shift.score > 0.3

    # categorical
    base_c = [\"a\"] * 700 + [\"b\"] * 300
    same_c = [\"a\"] * 690 + [\"b\"] * 310
    shift_c = [\"a\"] * 200 + [\"b\"] * 800
    assert chi_square(base_c, same_c).severity == \"none\"
    assert chi_square(base_c, shift_c).severity in (\"warn\", \"critical\")

    out = {
        \"numeric_same_ks_severity\": same_res.severity,
        \"numeric_shift_ks_severity\": shift_res.severity,
        \"numeric_same_psi\": psi_same.score,
        \"numeric_shift_psi\": psi_shift.score,
    }
    p = tmp_path / \"eval.json\"
    p.write_text(json.dumps(out))
    assert p.exists()
