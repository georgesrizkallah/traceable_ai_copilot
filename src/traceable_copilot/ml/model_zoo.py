"""Model zoo — comparative evaluation with probability calibration.

Five classifier families are trained on the same engine-labelled failure task and
compared on discrimination (ROC-AUC, PR-AUC), classification (accuracy, F1) and
*calibration* (Brier score, reliability curve). Calibration matters for a
risk tool: a predicted 0.8 should mean roughly an 80% chance of a real failure.
Reported as a table plus an ROC overlay and a reliability diagram.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


def build_model_zoo(seed: int = 7) -> dict:
    """Return the five untrained model estimators keyed by name. Extracted so
    the zoo's *structure* (which models, their names) can be verified without
    fitting anything — the training-quality assertions live in the slow
    integration test. This constructs estimator objects only; it fits no data
    and touches no dataset, so it is safe on a constrained CI machine."""
    from sklearn.ensemble import (GradientBoostingClassifier, HistGradientBoostingClassifier,
                                  RandomForestClassifier)
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=seed)),
        "mlp": make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(64, 32),
                             max_iter=400, random_state=seed, early_stopping=True)),
        "random_forest": RandomForestClassifier(n_estimators=300, random_state=seed),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=300, max_depth=3,
                             learning_rate=0.05, random_state=seed),
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=300, random_state=seed),
    }


def train_model_zoo(n: int = 6000, seed: int = 7, out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.calibration import calibration_curve
    from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
                                 f1_score, roc_auc_score, roc_curve)
    from sklearn.model_selection import train_test_split

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = np.array(ds["X"], float); y = np.array(ds["y_fail"], int)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)

    models = build_model_zoo(seed=seed)
    rows = {}
    roc_data = {}
    reliability = {}
    best, best_auc = None, -1
    for name, mdl in models.items():
        mdl.fit(Xtr, ytr)
        proba = mdl.predict_proba(Xte)[:, 1]
        pred = (proba > 0.5).astype(int)
        auc = float(roc_auc_score(yte, proba))
        rows[name] = {
            "accuracy": round(float(accuracy_score(yte, pred)), 4),
            "f1": round(float(f1_score(yte, pred, zero_division=0)), 4),
            "roc_auc": round(auc, 4),
            "pr_auc": round(float(average_precision_score(yte, proba)), 4),
            "brier": round(float(brier_score_loss(yte, proba)), 4),
        }
        fpr, tpr, _ = roc_curve(yte, proba)
        roc_data[name] = (fpr, tpr)
        frac_pos, mean_pred = calibration_curve(yte, proba, n_bins=10, strategy="quantile")
        reliability[name] = (mean_pred, frac_pos)
        if auc > best_auc:
            best_auc, best = auc, name

    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(11, 4.3))
        for name, (fpr, tpr) in roc_data.items():
            ax[0].plot(fpr, tpr, label=f"{name} ({rows[name]['roc_auc']})", lw=1.6)
        ax[0].plot([0, 1], [0, 1], "--", color="#888")
        ax[0].set_xlabel("false positive rate"); ax[0].set_ylabel("true positive rate")
        ax[0].set_title("ROC curves"); ax[0].legend(fontsize=8); ax[0].grid(alpha=0.3)
        ax[1].plot([0, 1], [0, 1], "--", color="#888", label="perfect")
        for name, (mp, fp) in reliability.items():
            ax[1].plot(mp, fp, "o-", label=name, ms=4, lw=1.4)
        ax[1].set_xlabel("mean predicted probability"); ax[1].set_ylabel("observed frequency")
        ax[1].set_title("Reliability (calibration) curves"); ax[1].legend(fontsize=8); ax[1].grid(alpha=0.3)
        plt.tight_layout(); plt.savefig(art / "model_zoo.png", dpi=120); plt.close()
    except Exception:
        pass

    out = {"task": "failure classification — comparative model zoo",
           "n_samples": n, "seed": seed, "models": rows, "best_by_roc_auc": best}
    (art / "model_zoo_metrics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(train_model_zoo()["models"], indent=2))
