"""Unsupervised learning over design parameters.

Two unsupervised models that add value the rules alone cannot:

* **Anomaly detection** (Isolation Forest): learns the manifold of "normal"
  designs from the engine-labelled distribution and flags members that sit far
  off it — unusual parameter *combinations* that may be modelling errors or
  novel risks no single rule encodes. Evaluated by injecting out-of-distribution
  members (extreme thickness/cover/spacing) and measuring how many are caught.
* **Archetype clustering** (KMeans): groups members into design archetypes so a
  portfolio can be summarised and outliers within a peer group surfaced.
  Reported with a silhouette score.

These are genuinely unsupervised: no labels are used to fit them. The anomaly
detector becomes a "look closer" signal layered on top of the deterministic
findings.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import numpy as np


def _artifact_dir(out_dir: str | None) -> Path:
    p = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _injected_anomalies(n: int, seed: int) -> list[list[float]]:
    """Out-of-distribution members with deliberately extreme parameter combinations."""
    from .features import FEATURE_NAMES, features_to_vector, member_to_features

    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        member = {
            "type": rng.choice(["wall", "slab"]),
            "thickness_mm": rng.choice([60, 80, 1200, 1500]),       # absurdly thin / thick
            "width_mm": 1000,
            "cover_mm": rng.choice([5, 120, 150]),                  # extreme cover
            "link_dia_mm": rng.choice([0, 25]),
            "reinforcement": {"main_bar_dia_mm": rng.choice([6, 50]),
                              "layers": rng.choice([1, 9]),
                              "bars_per_layer": rng.choice([1, 20]),
                              "bar_spacing_mm": rng.choice([15, 600])},
        }
        project = {"structure_type": "water_tank", "exposure_class": "XS3",
                   "concrete": {"fck_mpa": rng.choice([12, 90])}, "steel": {"fyk_mpa": 500}}
        rows.append(features_to_vector(member_to_features(member, project)))
    return rows


def train_unsupervised(n: int = 4000, seed: int = 7, out_dir: str | None = None,
                       make_plots: bool = True) -> dict[str, Any]:
    from sklearn.cluster import KMeans
    from sklearn.ensemble import IsolationForest
    from sklearn.metrics import silhouette_score
    from sklearn.preprocessing import StandardScaler

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = np.array(ds["X"], dtype=float)
    scaler = StandardScaler().fit(X)
    Xs = scaler.transform(X)

    # --- Isolation Forest anomaly detection ---
    iso = IsolationForest(n_estimators=200, contamination=0.05, random_state=seed)
    iso.fit(Xs)
    inlier_pred = iso.predict(Xs)  # 1 = inlier, -1 = outlier
    normal_flagged = float((inlier_pred == -1).mean())

    anomalies = np.array(_injected_anomalies(400, seed + 1), dtype=float)
    anomaly_pred = iso.predict(scaler.transform(anomalies))
    detection_rate = float((anomaly_pred == -1).mean())

    # --- KMeans archetypes ---
    best = {"k": None, "silhouette": -1.0}
    sil_by_k = {}
    for k in (3, 4, 5, 6):
        km = KMeans(n_clusters=k, random_state=seed, n_init=10).fit(Xs)
        sil = float(silhouette_score(Xs, km.labels_))
        sil_by_k[k] = round(sil, 4)
        if sil > best["silhouette"]:
            best = {"k": k, "silhouette": round(sil, 4)}

    art = _artifact_dir(out_dir)
    if make_plots:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            from sklearn.decomposition import PCA

            pca = PCA(n_components=2, random_state=seed).fit(Xs)
            P = pca.transform(Xs)
            A = pca.transform(scaler.transform(anomalies))
            plt.figure(figsize=(6, 4.5))
            plt.scatter(P[:, 0], P[:, 1], s=6, alpha=0.35, label="normal designs", color="#2563a8")
            plt.scatter(A[:, 0], A[:, 1], s=14, alpha=0.7, label="injected anomalies",
                        color="#c0392b", marker="x")
            plt.xlabel("PC1"); plt.ylabel("PC2")
            plt.title("Design parameter space (PCA) — anomalies fall outside the manifold")
            plt.legend(); plt.grid(alpha=0.3); plt.tight_layout()
            plt.savefig(art / "anomaly_pca.png", dpi=120); plt.close()
        except Exception:
            pass

    result = {
        "anomaly_detection": {
            "model": "IsolationForest(n_estimators=200, contamination=0.05)",
            "normal_flagged_rate": round(normal_flagged, 4),
            "injected_anomaly_detection_rate": round(detection_rate, 4),
            "n_injected": int(anomalies.shape[0]),
        },
        "clustering": {"silhouette_by_k": sil_by_k, "best": best},
        "n_samples": n, "seed": seed,
    }
    (art / "unsupervised_metrics.json").write_text(json.dumps(result, indent=2))
    try:
        import joblib
        joblib.dump({"scaler": scaler, "iso": iso, "feature_names": ds["feature_names"]},
                    art / "anomaly_iso.joblib")
    except Exception:
        pass
    return result


if __name__ == "__main__":
    print(json.dumps(train_unsupervised(n=4000), indent=2))
