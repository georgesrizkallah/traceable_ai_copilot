"""Supervised multi-discipline model (building level), with cross-validation.

Trains an MLP (and a logistic baseline) to predict whether a building will incur
any multi-discipline failure (fire / MEP / plumbing / accessibility /
environmental) from its aggregate features, plus a multiclass model for the
worst-affected discipline. Reported with stratified k-fold cross-validation
(mean +/- std) so the numbers reflect robustness across folds, not a single
lucky split — the kind of evidence a technical reviewer asks for.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


def _artifact_dir(out_dir: str | None) -> Path:
    p = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    p.mkdir(parents=True, exist_ok=True)
    return p


def train_building_model(n: int = 6000, seed: int = 11, out_dir: str | None = None,
                         folds: int = 5) -> dict[str, Any]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
    from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import LabelEncoder, StandardScaler

    from .building_synth import generate_building_dataset

    ds = generate_building_dataset(n=n, seed=seed)
    X = np.array(ds["X"], dtype=float)
    y = np.array(ds["y_fail"], dtype=int)
    disc = np.array(ds["y_discipline"])

    def _mlp():
        return make_pipeline(StandardScaler(),
                             MLPClassifier(hidden_layer_sizes=(64, 32), activation="relu",
                                           alpha=1e-4, max_iter=400, random_state=seed,
                                           early_stopping=True, n_iter_no_change=15))

    def _logit():
        return make_pipeline(StandardScaler(),
                             LogisticRegression(max_iter=1000, random_state=seed))

    skf = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    cv_auc = cross_val_score(_mlp(), X, y, cv=skf, scoring="roc_auc")
    cv_f1 = cross_val_score(_mlp(), X, y, cv=skf, scoring="f1")
    cv_acc = cross_val_score(_mlp(), X, y, cv=skf, scoring="accuracy")
    base_auc = cross_val_score(_logit(), X, y, cv=skf, scoring="roc_auc")

    # Final held-out test for confusion / point metrics.
    X_tr, X_te, y_tr, y_te, d_tr, d_te = train_test_split(
        X, y, disc, test_size=0.25, random_state=seed, stratify=y)
    mlp = _mlp().fit(X_tr, y_tr)
    p_te = mlp.predict(X_te); proba = mlp.predict_proba(X_te)[:, 1]

    # discipline multiclass
    mask_tr, mask_te = d_tr != "none", d_te != "none"
    disc_metrics: dict[str, Any] = {"note": "insufficient data"}
    if mask_tr.sum() > 50 and mask_te.sum() > 20 and len(set(d_tr[mask_tr])) > 1:
        le = LabelEncoder().fit(disc[disc != "none"])
        md = make_pipeline(StandardScaler(),
                           MLPClassifier(hidden_layer_sizes=(48,), max_iter=500, random_state=seed))
        md.fit(X_tr[mask_tr], le.transform(d_tr[mask_tr]))
        dp = le.inverse_transform(md.predict(X_te[mask_te]))
        disc_metrics = {
            "accuracy": round(float(accuracy_score(d_te[mask_te], dp)), 4),
            "macro_f1": round(float(f1_score(d_te[mask_te], dp, average="macro", zero_division=0)), 4),
            "classes": sorted(set(d_te[mask_te].tolist())),
        }

    art = _artifact_dir(out_dir)
    try:
        from .explain import permutation_feature_importance
        feat_importance = permutation_feature_importance(
            mlp, X_te, y_te, ds["feature_names"],
            out_png=str(art / "feature_importance_building.png"),
            title="Multi-discipline model — permutation feature importance")
    except Exception:
        feat_importance = []

    result = {
        "task": "multi-discipline building failure prediction",
        "disciplines": ["fire", "mep", "plumbing", "accessibility", "environmental"],
        "n_samples": n, "n_features": len(ds["feature_names"]), "folds": folds, "seed": seed,
        "class_balance": {"fail": int(y.sum()), "pass": int((y == 0).sum())},
        "cv_mlp": {
            "roc_auc_mean": round(float(cv_auc.mean()), 4), "roc_auc_std": round(float(cv_auc.std()), 4),
            "f1_mean": round(float(cv_f1.mean()), 4), "f1_std": round(float(cv_f1.std()), 4),
            "accuracy_mean": round(float(cv_acc.mean()), 4), "accuracy_std": round(float(cv_acc.std()), 4),
        },
        "cv_logistic_baseline": {
            "roc_auc_mean": round(float(base_auc.mean()), 4), "roc_auc_std": round(float(base_auc.std()), 4),
        },
        "test_point": {
            "accuracy": round(float(accuracy_score(y_te, p_te)), 4),
            "f1": round(float(f1_score(y_te, p_te, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_te, proba)), 4),
        },
        "discipline_multiclass": disc_metrics,
        "top_features": feat_importance[:8],
    }
    (art / "building_metrics.json").write_text(json.dumps(result, indent=2))
    try:
        import joblib
        joblib.dump({"model": mlp, "feature_names": ds["feature_names"]}, art / "building_mlp.joblib")
    except Exception:
        pass
    return result


if __name__ == "__main__":
    print(json.dumps(train_building_model(n=6000), indent=2))
