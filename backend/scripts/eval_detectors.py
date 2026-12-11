from __future__ import annotations

import argparse
import json

import numpy as np

from app.detectors.categorical import chi_square, js_categorical, psi_categorical
from app.detectors.numeric import jensen_shannon_numeric, ks_test, psi_numeric, wasserstein


def run() -> dict:
    rng = np.random.default_rng(42)
    base_num = rng.normal(0, 1, 2000)
    same_num = rng.normal(0, 1, 1000)
    shift_num = rng.normal(2.0, 1.2, 1000)

    base_cat = ["a"] * 700 + ["b"] * 200 + ["c"] * 100
    same_cat = ["a"] * 690 + ["b"] * 210 + ["c"] * 100
    shift_cat = ["a"] * 200 + ["b"] * 200 + ["c"] * 600

    results = {
        "numeric": {
            "same": {
                "psi": psi_numeric(base_num, same_num).severity,
                "ks": ks_test(base_num, same_num).severity,
                "wasserstein": wasserstein(base_num, same_num).severity,
                "js": jensen_shannon_numeric(base_num, same_num).severity,
            },
            "shifted": {
                "psi": psi_numeric(base_num, shift_num).severity,
                "ks": ks_test(base_num, shift_num).severity,
                "wasserstein": wasserstein(base_num, shift_num).severity,
                "js": jensen_shannon_numeric(base_num, shift_num).severity,
            },
        },
        "categorical": {
            "same": {
                "chi_square": chi_square(base_cat, same_cat).severity,
                "psi": psi_categorical(base_cat, same_cat).severity,
                "js": js_categorical(base_cat, same_cat).severity,
            },
            "shifted": {
                "chi_square": chi_square(base_cat, shift_cat).severity,
                "psi": psi_categorical(base_cat, shift_cat).severity,
                "js": js_categorical(base_cat, shift_cat).severity,
            },
        },
    }
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    res = run()
    if args.json:
        print(json.dumps(res, indent=2))
        return
    print("Drift detector evaluation (synthetic)")
    print("=====================================")
    for domain, cases in res.items():
        print(f"\\n[{domain}]")
        for case, detectors in cases.items():
            print(f"  {case}:")
            for name, sev in detectors.items():
                print(f"    - {name}: {sev}")


if __name__ == "__main__":
    main()
