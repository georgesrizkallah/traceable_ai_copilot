"""Supervised learning: predict design failures from parameters.

Two models are trained on the engine-labelled dataset:

* a **multi-layer perceptron** (a small neural network) — the "deep" model;
* a **logistic-regression baseline** for honest comparison.

Both predict whether a member will fail at least one detailing check
(binary), and a second MLP predicts the worst-affected discipline (multiclass).
Reported on a held-out test split: accuracy, precision, recall, F1, ROC-AUC,
plus a learning curve so the reader can see the model is actually learning from
data rather than memorising. The point is not to replace the deterministic
engine (which remains the decision-maker) but to (a) prove the parameter→risk
relationship is learnable, (b) give a fast pre-screen, and (c) generalise to
parameter combinations between the sampled points.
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


def train_supervised(n: int = 4000, seed: int = 7, out_dir: str | None = None,
                     make_plots: bool = True) -> dict[str, Any]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                                  f1_score, precision_score, recall_score, roc_auc_score)
    from sklearn.model_selection import learning_curve, train_test_split
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = np.array(ds["X"], dtype=float)
    y = np.array(ds["y_fail"], dtype=int)
    disc = np.array(ds["y_discipline"])

    X_tr, X_te, y_tr, y_te, d_tr, d_te = train_test_split(
        X, y, disc, test_size=0.25, random_state=seed, stratify=y)

    # --- deep model: MLP classifier (binary fail / no-fail) ---
    mlp = make_pipeline(StandardScaler(),
                        MLPClassifier(hidden_layer_sizes=(64, 32), activation="relu",
                                      alpha=1e-4, max_iter=400, random_state=seed,
                                      early_stopping=True, n_iter_no_change=15))
    mlp.fit(X_tr, y_tr)
    p_te = mlp.predict(X_te)
    proba_te = mlp.predict_proba(X_te)[:, 1]

    # --- baseline: logistic regression ---
    logit = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=seed))
    logit.fit(X_tr, y_tr)
    lp_te = logit.predict(X_te)
    lproba_te = logit.predict_proba(X_te)[:, 1]

    def _metrics(y_true, y_pred, y_proba) -> dict[str, float]:
        return {
            "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
            "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_true, y_proba)), 4),
        }

    mlp_metrics = _metrics(y_te, p_te, proba_te)
    logit_metrics = _metrics(y_te, lp_te, lproba_te)
    cm = confusion_matrix(y_te, p_te).tolist()

    # --- k-fold cross-validation (robustness: mean +/- std across folds) ---
    from sklearn.model_selection import cross_val_score
    cv_pipe = make_pipeline(StandardScaler(),
                            MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=300,
                                          random_state=seed, early_stopping=True))
    cv_auc = cross_val_score(cv_pipe, X, y, cv=5, scoring="roc_auc")
    cv_f1 = cross_val_score(cv_pipe, X, y, cv=5, scoring="f1")
    cv_metrics = {
        "folds": 5,
        "roc_auc_mean": round(float(cv_auc.mean()), 4), "roc_auc_std": round(float(cv_auc.std()), 4),
        "f1_mean": round(float(cv_f1.mean()), 4), "f1_std": round(float(cv_f1.std()), 4),
    }

    # --- multiclass: worst discipline (only where something is open) ---
    mask_tr = d_tr != "none"
    mask_te = d_te != "none"
    disc_metrics: dict[str, Any] = {"note": "insufficient multiclass data"}
    if mask_tr.sum() > 50 and mask_te.sum() > 20 and len(set(d_tr[mask_tr])) > 1:
        from sklearn.preprocessing import LabelEncoder

        le = LabelEncoder().fit(disc[disc != "none"])
        mlp_disc = make_pipeline(StandardScaler(),
                                 MLPClassifier(hidden_layer_sizes=(48,), max_iter=500,
                                               random_state=seed))
        mlp_disc.fit(X_tr[mask_tr], le.transform(d_tr[mask_tr]))
        dp = le.inverse_transform(mlp_disc.predict(X_te[mask_te]))
        disc_metrics = {
            "accuracy": round(float(accuracy_score(d_te[mask_te], dp)), 4),
            "macro_f1": round(float(f1_score(d_te[mask_te], dp, average="macro", zero_division=0)), 4),
            "classes": sorted(set(d_te[mask_te].tolist())),
            "report": classification_report(d_te[mask_te], dp, zero_division=0, output_dict=True),
        }

    art = _artifact_dir(out_dir)

    # --- explainability: permutation feature importance ---
    try:
        from .explain import permutation_feature_importance
        feat_importance = permutation_feature_importance(
            mlp, X_te, y_te, ds["feature_names"],
            out_png=str(art / "feature_importance_structural.png"),
            title="Structural model — permutation feature importance")
    except Exception:
        feat_importance = []

    # --- learning curve (MLP) ---
    lc = None
    if make_plots:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            sizes, train_scores, val_scores = learning_curve(
                make_pipeline(StandardScaler(),
                              MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=300,
                                            random_state=seed, early_stopping=True)),
                X, y, cv=4, train_sizes=np.linspace(0.1, 1.0, 6),
                scoring="f1", random_state=seed)
            tr_mean, val_mean = train_scores.mean(1), val_scores.mean(1)
            lc = {"sizes": sizes.tolist(), "train_f1": tr_mean.tolist(), "val_f1": val_mean.tolist()}
            plt.figure(figsize=(6, 4))
            plt.plot(sizes, tr_mean, "o-", label="train F1", color="#2563a8")
            plt.plot(sizes, val_mean, "s-", label="validation F1", color="#c0392b")
            plt.fill_between(sizes, val_scores.min(1), val_scores.max(1), alpha=0.1, color="#c0392b")
            plt.xlabel("training examples"); plt.ylabel("F1 score")
            plt.title("MLP learning curve — failure prediction")
            plt.legend(); plt.grid(alpha=0.3); plt.tight_layout()
            plt.savefig(art / "learning_curve.png", dpi=120); plt.close()
        except Exception:
            lc = None

    result = {
        "task": "binary failure prediction (member fails >=1 detailing check)",
        "n_samples": n, "n_features": len(ds["feature_names"]), "seed": seed,
        "class_balance": {"fail": int(y.sum()), "pass": int((y == 0).sum())},
        "mlp": mlp_metrics,
        "logistic_baseline": logit_metrics,
        "mlp_confusion_matrix": cm,
        "discipline_multiclass": disc_metrics,
        "cross_validation": cv_metrics,
        "top_features": feat_importance[:8],
        "learning_curve": lc,
    }
    (art / "supervised_metrics.json").write_text(json.dumps(result, indent=2))

    # Persist the trained model for inference use.
    try:
        import joblib
        joblib.dump({"model": mlp, "feature_names": ds["feature_names"]}, art / "failure_mlp.joblib")
    except Exception:
        pass

    return result


if __name__ == "__main__":
    m = train_supervised(n=4000)
    print(json.dumps({"mlp": m["mlp"], "logistic_baseline": m["logistic_baseline"]}, indent=2))
