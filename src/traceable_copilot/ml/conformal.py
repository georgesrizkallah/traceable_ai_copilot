"""Conformal prediction — distribution-free uncertainty.

A point probability is not a guarantee. Split (inductive) conformal prediction
turns any trained classifier into prediction *sets* with a finite-sample coverage
guarantee: for a target error rate alpha, the true label is contained in the set
with probability >= 1 - alpha, under exchangeability alone — no distributional
assumptions. We calibrate the non-conformity threshold on a held-out split and
verify the empirical coverage on a fresh test set matches the target, which is
the honest way to attach confidence to a risk prediction.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


def split_conformal(n: int = 6000, seed: int = 7, alphas=(0.05, 0.10, 0.20),
                    out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.model_selection import train_test_split

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = np.array(ds["X"], float); y = np.array(ds["y_fail"], int)
    # train / calibration / test split
    Xtr, Xtmp, ytr, ytmp = train_test_split(X, y, test_size=0.5, random_state=seed, stratify=y)
    Xcal, Xte, ycal, yte = train_test_split(Xtmp, ytmp, test_size=0.5, random_state=seed, stratify=ytmp)

    clf = GradientBoostingClassifier(n_estimators=300, max_depth=3, learning_rate=0.05,
                                     random_state=seed).fit(Xtr, ytr)
    # non-conformity score = 1 - predicted prob of the true class
    cal_proba = clf.predict_proba(Xcal)
    cal_scores = 1.0 - cal_proba[np.arange(len(ycal)), ycal]

    te_proba = clf.predict_proba(Xte)
    results = {}
    for alpha in alphas:
        # quantile with finite-sample correction
        k = int(np.ceil((len(cal_scores) + 1) * (1 - alpha)))
        qhat = np.sort(cal_scores)[min(k - 1, len(cal_scores) - 1)]
        # prediction set = classes whose (1 - prob) <= qhat
        in_set = (1.0 - te_proba) <= qhat
        covered = in_set[np.arange(len(yte)), yte]
        coverage = float(covered.mean())
        avg_size = float(in_set.sum(axis=1).mean())
        results[f"alpha_{alpha}"] = {
            "target_coverage": round(1 - alpha, 3),
            "empirical_coverage": round(coverage, 3),
            "avg_set_size": round(avg_size, 3),
            "qhat": round(float(qhat), 4),
        }

    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    out = {"task": "split conformal prediction (coverage guarantee)",
           "n_calibration": int(len(ycal)), "n_test": int(len(yte)),
           "nonconformity": "1 - p(true class)", "results": results, "seed": seed}
    (art / "conformal_metrics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(split_conformal(), indent=2))
