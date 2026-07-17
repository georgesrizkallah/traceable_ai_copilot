"""Explainability for the learned models.

A traceable product should not ship a black box. Two honest, model-agnostic
explanations are provided:

* **Global permutation importance** — how much test performance drops when each
  feature is shuffled, i.e. which inputs the model actually relies on. Saved as a
  bar chart and a ranked list.
* **Per-prediction attribution** — for a single design, an occlusion estimate of
  how much each feature pushes the predicted failure probability up or down
  (feature value vs the population median). This lets a finding say *why* the
  model flagged a member, in the same spirit as the deterministic citations.

Both are computed from the trained sklearn pipeline with no extra dependencies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np


def permutation_feature_importance(estimator, X, y, feature_names: list[str],
                                   out_png: str | None = None, top: int = 12,
                                   seed: int = 7, title: str = "") -> list[dict[str, Any]]:
    from sklearn.inspection import permutation_importance

    r = permutation_importance(estimator, X, y, n_repeats=10, random_state=seed,
                               scoring="roc_auc")
    order = np.argsort(r.importances_mean)[::-1]
    ranked = [{"feature": feature_names[i],
               "importance": round(float(r.importances_mean[i]), 5),
               "std": round(float(r.importances_std[i]), 5)} for i in order]

    if out_png:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            sel = ranked[:top][::-1]
            names = [d["feature"] for d in sel]
            vals = [d["importance"] for d in sel]
            errs = [d["std"] for d in sel]
            plt.figure(figsize=(7, 5))
            plt.barh(names, vals, xerr=errs, color="#2563a8", alpha=0.85)
            plt.xlabel("drop in ROC-AUC when feature is shuffled")
            plt.title(title or "Permutation feature importance")
            plt.grid(axis="x", alpha=0.3); plt.tight_layout()
            plt.savefig(out_png, dpi=120); plt.close()
        except Exception:
            pass
    return ranked


def prediction_attribution(estimator, x_row: list[float], X_background,
                           feature_names: list[str], top: int = 6) -> list[dict[str, Any]]:
    """Occlusion attribution: replace each feature with the background median and
    measure the change in predicted failure probability. Positive => the actual
    value raised the predicted risk."""
    X_bg = np.asarray(X_background, dtype=float)
    med = np.median(X_bg, axis=0)
    x = np.asarray(x_row, dtype=float).reshape(1, -1)
    base = float(estimator.predict_proba(x)[0, 1])
    contribs = []
    for i in range(x.shape[1]):
        xp = x.copy()
        xp[0, i] = med[i]
        p = float(estimator.predict_proba(xp)[0, 1])
        contribs.append({"feature": feature_names[i], "value": round(float(x[0, i]), 3),
                         "contribution": round(base - p, 4)})
    contribs.sort(key=lambda d: abs(d["contribution"]), reverse=True)
    return {"base_fail_probability": round(base, 4), "top_drivers": contribs[:top]}
