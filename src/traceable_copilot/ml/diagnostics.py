"""Critical appraisal of the learned layer — the honest diagnostics.

The classifiers in this project are trained on labels produced by the project's
own deterministic engine. That is a deliberate methodological choice (the engine
is a perfect, reproducible oracle for the *demonstration* task), but it has a
consequence a reviewer must not be allowed to miss: high accuracy is, in part,
the model rediscovering rules it was shown. This module quantifies that and the
other threats to validity, producing evidence rather than reassurance:

* **Label-shuffle (permutation) test** — retrain on randomly permuted labels; a
  sound pipeline must collapse to chance (ROC-AUC ~0.5). Failure to collapse would
  indicate leakage or an evaluation bug.
* **Learning curves** — performance vs training-set size, to expose whether the
  model is data-starved or saturated.
* **Feature-group ablations** — remove each engineered feature group and measure
  the AUC drop, separating genuine signal from redundancy.
* **Calibration error (ECE)** — beyond Brier, the expected calibration error.
* **Distribution-shift stress test** — evaluate on out-of-range geometries the
  training distribution never covered, to estimate generalisation honestly.
* **Circularity / linear-recoverability** — how much of the label can a simple
  linear model recover, indicating how much the "learning" is just re-deriving
  thresholds.

None of these flatter the model; they are written so the report can state the
limitations with numbers attached.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


def _data(n: int, seed: int):
    from .synth import generate_dataset
    ds = generate_dataset(n=n, seed=seed)
    return np.array(ds["X"], float), np.array(ds["y_fail"], int), list(ds["feature_names"])


def _fresh_model(seed: int):
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(),
                         MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=300,
                                       random_state=seed, early_stopping=True))


def label_shuffle_test(n: int = 4000, seed: int = 7, repeats: int = 5) -> dict[str, Any]:
    """Retrain on permuted labels; AUC must collapse to ~0.5 (no leakage)."""
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    X, y, _ = _data(n, seed)
    rng = np.random.default_rng(seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)

    real = _fresh_model(seed).fit(Xtr, ytr)
    real_auc = float(roc_auc_score(yte, real.predict_proba(Xte)[:, 1]))

    shuffled_aucs = []
    for r in range(repeats):
        yp = rng.permutation(ytr)
        m = _fresh_model(seed + r).fit(Xtr, yp)
        shuffled_aucs.append(float(roc_auc_score(yte, m.predict_proba(Xte)[:, 1])))
    return {
        "real_label_auc": round(real_auc, 4),
        "shuffled_label_auc_mean": round(float(np.mean(shuffled_aucs)), 4),
        "shuffled_label_auc_std": round(float(np.std(shuffled_aucs)), 4),
        "collapses_to_chance": bool(abs(np.mean(shuffled_aucs) - 0.5) < 0.08),
        "interpretation": "Shuffled-label AUC ~0.5 confirms the signal is in the "
                          "feature-label relationship, not leakage or an evaluation artefact.",
    }


def learning_curve(n: int = 6000, seed: int = 7,
                   fractions=(0.05, 0.1, 0.2, 0.4, 0.7, 1.0),
                   out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    X, y, _ = _data(n, seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=seed, stratify=y)
    pts = []
    for fr in fractions:
        k = max(50, int(len(Xtr) * fr))
        m = _fresh_model(seed).fit(Xtr[:k], ytr[:k])
        tr_auc = float(roc_auc_score(ytr[:k], m.predict_proba(Xtr[:k])[:, 1]))
        te_auc = float(roc_auc_score(yte, m.predict_proba(Xte)[:, 1]))
        pts.append({"n_train": k, "train_auc": round(tr_auc, 4), "test_auc": round(te_auc, 4)})

    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ns = [p["n_train"] for p in pts]
        plt.figure(figsize=(6, 4))
        plt.plot(ns, [p["train_auc"] for p in pts], "o-", label="train", color="#c0392b")
        plt.plot(ns, [p["test_auc"] for p in pts], "o-", label="test", color="#2563a8")
        plt.xlabel("training samples"); plt.ylabel("ROC-AUC")
        plt.title("Learning curve"); plt.legend(); plt.grid(alpha=0.3)
        plt.tight_layout(); plt.savefig(art / "diag_learning_curve.png", dpi=120); plt.close()
    except Exception:
        pass
    gap = pts[-1]["train_auc"] - pts[-1]["test_auc"]
    return {"points": pts, "final_generalisation_gap": round(gap, 4),
            "interpretation": "A small train/test gap at full size indicates the model is not "
                              "badly over-fitting; a flat tail indicates added data yields little."}


def feature_group_ablation(n: int = 4000, seed: int = 7) -> dict[str, Any]:
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    X, y, names = _data(n, seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)
    base = float(roc_auc_score(yte, _fresh_model(seed).fit(Xtr, ytr).predict_proba(Xte)[:, 1]))

    groups = {
        "cover_exposure": [i for i, nm in enumerate(names)
                           if "cover" in nm or "exposure" in nm],
        "reinforcement": [i for i, nm in enumerate(names)
                          if any(k in nm for k in ("bar", "layer", "as_", "spacing", "rho"))],
        "geometry": [i for i, nm in enumerate(names)
                     if any(k in nm for k in ("thickness", "depth", "span", "width"))],
        "water_retaining": [i for i, nm in enumerate(names)
                            if any(k in nm for k in ("waterstop", "joint", "kicker"))],
    }
    rows = {}
    for g, idx in groups.items():
        if not idx:
            continue
        keep = [i for i in range(X.shape[1]) if i not in idx]
        a = float(roc_auc_score(yte, _fresh_model(seed).fit(Xtr[:, keep], ytr)
                                .predict_proba(Xte[:, keep])[:, 1]))
        rows[g] = {"auc_without_group": round(a, 4), "auc_drop": round(base - a, 4),
                   "n_features_removed": len(idx)}
    rows = dict(sorted(rows.items(), key=lambda kv: kv[1]["auc_drop"], reverse=True))
    return {"baseline_auc": round(base, 4), "ablations": rows,
            "interpretation": "The group whose removal drops AUC most carries the most "
                              "non-redundant signal."}


def expected_calibration_error(n: int = 5000, seed: int = 7, bins: int = 10) -> dict[str, Any]:
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.model_selection import train_test_split

    X, y, _ = _data(n, seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=seed, stratify=y)
    clf = GradientBoostingClassifier(n_estimators=200, max_depth=3, random_state=seed).fit(Xtr, ytr)
    p = clf.predict_proba(Xte)[:, 1]
    edges = np.linspace(0, 1, bins + 1)
    ece = 0.0
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= edges[i + 1])
        if m.sum() == 0:
            continue
        conf = p[m].mean(); acc = yte[m].mean()
        ece += (m.sum() / len(p)) * abs(conf - acc)
    return {"expected_calibration_error": round(float(ece), 4), "bins": bins,
            "interpretation": "ECE is the average gap between predicted confidence and observed "
                              "accuracy; lower is better-calibrated."}


def distribution_shift_test(n: int = 4000, seed: int = 7) -> dict[str, Any]:
    """Train on the normal distribution; test on deliberately out-of-range geometries."""
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    from .synth import generate_dataset

    X, y, _ = _data(n, seed)
    Xtr, Xte_in, ytr, yte_in = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)
    model = _fresh_model(seed).fit(Xtr, ytr)
    in_auc = float(roc_auc_score(yte_in, model.predict_proba(Xte_in)[:, 1]))

    # OOD: scale geometric features beyond the training envelope
    ds2 = generate_dataset(n=1500, seed=seed + 999)
    Xood = np.array(ds2["X"], float) * 1.6
    yood = np.array(ds2["y_fail"], int)
    try:
        ood_auc = float(roc_auc_score(yood, model.predict_proba(Xood)[:, 1]))
    except Exception:
        ood_auc = float("nan")
    return {"in_distribution_auc": round(in_auc, 4),
            "shifted_auc": round(ood_auc, 4) if ood_auc == ood_auc else None,
            "degradation": round(in_auc - ood_auc, 4) if ood_auc == ood_auc else None,
            "interpretation": "AUC drop under geometric shift estimates how far the model can be "
                              "trusted beyond the distribution it was trained on. This is a "
                              "limitation, not a defect: production needs real, varied data."}


def circularity_analysis(n: int = 4000, seed: int = 7) -> dict[str, Any]:
    """How much of the label a plain linear model recovers — i.e. how 'rule-like' the task is."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier

    X, y, _ = _data(n, seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)
    lin = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(Xtr, ytr)
    lin_auc = float(roc_auc_score(yte, lin.predict_proba(Xte)[:, 1]))
    stump = DecisionTreeClassifier(max_depth=3, random_state=seed).fit(Xtr, ytr)
    stump_auc = float(roc_auc_score(yte, stump.predict_proba(Xte)[:, 1]))
    return {"linear_auc": round(lin_auc, 4), "shallow_tree_auc": round(stump_auc, 4),
            "interpretation": "Because labels come from threshold rules, even a linear model and a "
                              "depth-3 tree recover much of the signal. The neural net's marginal "
                              "gain over these is the honest measure of what 'learning' adds here; "
                              "the value of the ML layer is in anomaly detection, ranking, "
                              "calibrated uncertainty and the upgrade path to real labels, not in "
                              "beating the rules it was trained on."}


def run_all_diagnostics(out_dir: str | None = None, fast: bool = False) -> dict[str, Any]:
    n = 2000 if fast else 4000
    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    out = {
        "label_shuffle_test": label_shuffle_test(n=n, repeats=3 if fast else 5),
        "learning_curve": learning_curve(n=n + 2000, out_dir=str(art)),
        "feature_group_ablation": feature_group_ablation(n=n),
        "expected_calibration_error": expected_calibration_error(n=n + 1000),
        "distribution_shift_test": distribution_shift_test(n=n),
        "circularity_analysis": circularity_analysis(n=n),
    }
    (art / "diagnostics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(run_all_diagnostics(fast=True), indent=2))
