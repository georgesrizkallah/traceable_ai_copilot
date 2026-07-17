"""Hyperparameter search and design-space embedding.

Two supporting analyses: a randomised hyperparameter search over the MLP (so the
chosen architecture is justified, not assumed), and a 2-D embedding of the design
space (PCA and t-SNE) coloured by the engine's verdict, to show the failure
region is genuinely structured rather than random.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


def hyperparameter_search(n: int = 4000, seed: int = 7, n_iter: int = 25,
                          out_dir: str | None = None) -> dict[str, Any]:
    from scipy.stats import loguniform
    from sklearn.model_selection import RandomizedSearchCV
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = np.array(ds["X"], float); y = np.array(ds["y_fail"], int)
    pipe = Pipeline([("sc", StandardScaler()),
                     ("mlp", MLPClassifier(max_iter=400, random_state=seed, early_stopping=True))])
    space = {
        "mlp__hidden_layer_sizes": [(32,), (64,), (64, 32), (96, 48), (128, 64, 32)],
        "mlp__alpha": loguniform(1e-5, 1e-2),
        "mlp__learning_rate_init": loguniform(1e-4, 5e-2),
        "mlp__activation": ["relu", "tanh"],
    }
    search = RandomizedSearchCV(pipe, space, n_iter=n_iter, cv=4, scoring="roc_auc",
                                random_state=seed, n_jobs=1)
    search.fit(X, y)
    best = {k.replace("mlp__", ""): (list(v) if isinstance(v, tuple) else
            (round(float(v), 6) if isinstance(v, float) else v))
            for k, v in search.best_params_.items()}
    out = {"task": "MLP hyperparameter search (randomised, 4-fold, ROC-AUC)",
           "n_iter": n_iter, "best_cv_roc_auc": round(float(search.best_score_), 4),
           "best_params": best, "seed": seed}
    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    (art / "hyperopt_metrics.json").write_text(json.dumps(out, indent=2))
    return out


def embed_design_space(n: int = 2500, seed: int = 7, out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE
    from sklearn.preprocessing import StandardScaler

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = StandardScaler().fit_transform(np.array(ds["X"], float))
    y = np.array(ds["y_fail"], int)
    pca = PCA(n_components=2, random_state=seed).fit(X)
    P = pca.transform(X)
    var = [round(float(v), 4) for v in pca.explained_variance_ratio_]

    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        T = TSNE(n_components=2, random_state=seed, perplexity=30, init="pca",
                 learning_rate="auto").fit_transform(X)
        fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
        for P2, title, axi in [(P, f"PCA (var {var})", ax[0]), (T, "t-SNE", ax[1])]:
            axi.scatter(P2[y == 0, 0], P2[y == 0, 1], s=6, alpha=0.4, c="#1e8449", label="compliant")
            axi.scatter(P2[y == 1, 0], P2[y == 1, 1], s=6, alpha=0.4, c="#c0392b", label="failure")
            axi.set_title(title); axi.legend(fontsize=8); axi.grid(alpha=0.3)
        plt.tight_layout(); plt.savefig(art / "design_space_embedding.png", dpi=120); plt.close()
    except Exception:
        pass
    out = {"task": "design-space embedding (PCA + t-SNE)", "n_samples": n,
           "pca_explained_variance_ratio": var, "seed": seed}
    (art / "embedding_metrics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(hyperparameter_search(), indent=2))
    print(json.dumps(embed_design_space(), indent=2))
