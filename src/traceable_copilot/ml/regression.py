"""Regression — learning the Eurocode 2 capacity surrogate.

A different ML task from the classifiers: predict the *continuous* utilisation
(demand / resistance) of a loaded member, with the deterministic EC2 engine as
the ground-truth labeller. A fast learned surrogate of the capacity calculation
is genuinely useful for screening thousands of members, and the regression
metrics (R^2, MAE, RMSE) plus a residual plot show the model tracks the mechanics
rather than guessing. Models: gradient-boosted trees and a neural-net regressor,
against a linear baseline.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import numpy as np

from .. import structural_analysis as sa

REG_FEATURES = ["b_mm", "h_mm", "d_mm", "As_mm2", "rho", "fck", "span_mm",
                "K_support", "Med_kNm", "Ved_kN", "link_ratio"]
_K = {"simply_supported": 1.0, "end_span": 1.3, "interior": 1.5, "cantilever": 0.4}
_AREA = lambda dia: np.pi / 4.0 * dia * dia


def _sample(rng: random.Random) -> tuple[list[float], float]:
    b = rng.choice([250, 300, 350, 400])
    h = rng.choice([350, 450, 500, 600, 700])
    cover = rng.choice([30, 35, 40]); link = rng.choice([8, 10])
    dia = rng.choice([16, 20, 25, 32]); layers = rng.choice([1, 2]); per = rng.choice([2, 3, 4, 5])
    d = h - cover - link - dia / 2.0
    As = layers * per * _AREA(dia)
    fck = rng.choice([25, 30, 35, 40]); fyk = 500
    span = rng.choice([4000, 5000, 6000, 7500, 9000])
    support = rng.choice(list(_K))
    Med = rng.uniform(40, 420); Ved = rng.uniform(40, 320)
    s = rng.choice([150, 200, 250]); Asw = 2 * _AREA(link)
    rho = As / (b * d)

    fr = sa.flexural_capacity(b, d, As, fck, fyk, Med_kNm=Med)
    sr = sa.shear_capacity(b, d, As, fck, fyk, Ved_kN=Ved, Asw_mm2=Asw, s_mm=s)
    limit = sa.deflection_span_depth_limit(rho, fck, _K[support])
    defl_util = (span / d) / limit if limit else 0
    flex_util = fr.utilisation if fr.utilisation else 0
    shear_util = sr.utilisation if sr.utilisation else 0
    util = max(flex_util, shear_util, defl_util)

    feats = [b, h, d, As, rho, fck, span, _K[support], Med, Ved, Asw / s]
    return feats, float(min(util, 3.0))


def build_regression_dataset(n: int = 5000, seed: int = 13):
    rng = random.Random(seed)
    X, y = [], []
    for _ in range(n):
        f, u = _sample(rng)
        X.append(f); y.append(u)
    return np.array(X, dtype=float), np.array(y, dtype=float)


def train_regression(n: int = 5000, seed: int = 13, out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    from sklearn.model_selection import cross_val_score, train_test_split
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    X, y = build_regression_dataset(n, seed)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=seed)

    models = {
        "linear_baseline": make_pipeline(StandardScaler(), LinearRegression()),
        "gradient_boosting": GradientBoostingRegressor(n_estimators=300, max_depth=3,
                                                       learning_rate=0.05, random_state=seed),
        "mlp_regressor": make_pipeline(StandardScaler(),
                                       MLPRegressor(hidden_layer_sizes=(96, 48), max_iter=600,
                                                    random_state=seed, early_stopping=True)),
    }
    results = {}
    best_name, best_r2 = None, -1e9
    preds = {}
    for name, mdl in models.items():
        mdl.fit(Xtr, ytr)
        p = mdl.predict(Xte)
        preds[name] = p
        r2 = float(r2_score(yte, p))
        cvr2 = cross_val_score(mdl, X, y, cv=4, scoring="r2")
        results[name] = {
            "r2": round(r2, 4),
            "mae": round(float(mean_absolute_error(yte, p)), 4),
            "rmse": round(float(np.sqrt(mean_squared_error(yte, p))), 4),
            "cv_r2_mean": round(float(cvr2.mean()), 4), "cv_r2_std": round(float(cvr2.std()), 4),
        }
        if r2 > best_r2:
            best_r2, best_name = r2, name

    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        p = preds[best_name]
        fig, ax = plt.subplots(1, 2, figsize=(10, 4))
        ax[0].scatter(yte, p, s=7, alpha=0.4, color="#2563a8")
        lims = [0, max(yte.max(), p.max())]
        ax[0].plot(lims, lims, "--", color="#c0392b")
        ax[0].set_xlabel("true utilisation (EC2)"); ax[0].set_ylabel("predicted")
        ax[0].set_title(f"Predicted vs true — {best_name} (R²={results[best_name]['r2']})")
        ax[0].grid(alpha=0.3)
        resid = p - yte
        ax[1].scatter(p, resid, s=7, alpha=0.4, color="#6c3483")
        ax[1].axhline(0, color="#c0392b", ls="--")
        ax[1].set_xlabel("predicted utilisation"); ax[1].set_ylabel("residual")
        ax[1].set_title("Residuals"); ax[1].grid(alpha=0.3)
        plt.tight_layout(); plt.savefig(art / "regression_utilisation.png", dpi=120); plt.close()
    except Exception:
        pass

    out = {"task": "predict EC2 capacity utilisation (regression surrogate)",
           "n_samples": n, "n_features": len(REG_FEATURES), "seed": seed,
           "target": "max(flexure, shear, deflection) utilisation, clipped to [0,3]",
           "models": results, "best_model": best_name}
    (art / "regression_metrics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(train_regression()["models"], indent=2))
