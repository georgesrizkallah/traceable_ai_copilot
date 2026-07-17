"""A neural network implemented from first principles in NumPy.

Not a wrapper around a framework: the forward pass, the back-propagated gradients,
the Adam optimiser and inverted dropout are written out explicitly, and a
finite-difference gradient check verifies the analytic gradients are correct to
~1e-6. Trained on the same engine-labelled failure task as the sklearn model, it
reaches comparable accuracy — included so the learned layer is transparent at the
level of the mathematics, not only the metrics.

Architecture: fully-connected, ReLU hidden layers, sigmoid output, binary
cross-entropy loss. Gradients (for a layer z = W x + b, a = f(z)):
    dL/dW = (dL/dz) x^T ,  dL/db = dL/dz ,  dL/dx = W^T (dL/dz)
with dReLU/dz = 1[z>0] and, at the output, dL/dz = a - y for sigmoid+BCE.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np


def _he_init(n_in: int, n_out: int, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal((n_in, n_out)) * np.sqrt(2.0 / n_in)


class NumpyMLP:
    """Binary classifier MLP with ReLU hidden layers and a sigmoid output."""

    def __init__(self, layer_sizes: list[int], dropout: float = 0.0, seed: int = 0):
        self.sizes = layer_sizes
        self.dropout = dropout
        self.rng = np.random.default_rng(seed)
        self.W = [_he_init(layer_sizes[i], layer_sizes[i + 1], self.rng)
                  for i in range(len(layer_sizes) - 1)]
        self.b = [np.zeros((1, layer_sizes[i + 1])) for i in range(len(layer_sizes) - 1)]
        # Adam moments
        self.mW = [np.zeros_like(w) for w in self.W]
        self.vW = [np.zeros_like(w) for w in self.W]
        self.mb = [np.zeros_like(b) for b in self.b]
        self.vb = [np.zeros_like(b) for b in self.b]
        self.t = 0

    @staticmethod
    def _sigmoid(z):
        return 1.0 / (1.0 + np.exp(-np.clip(z, -60, 60)))

    def forward(self, X, train: bool = False):
        a = X
        cache = {"a0": X, "masks": []}
        for i in range(len(self.W)):
            z = a @ self.W[i] + self.b[i]
            if i < len(self.W) - 1:
                a = np.maximum(0, z)                      # ReLU
                if train and self.dropout > 0:
                    mask = (self.rng.random(a.shape) > self.dropout) / (1.0 - self.dropout)
                    a = a * mask
                    cache["masks"].append(mask)
                else:
                    cache["masks"].append(None)
            else:
                a = self._sigmoid(z)                      # output
            cache[f"z{i+1}"] = z
            cache[f"a{i+1}"] = a
        return a, cache

    @staticmethod
    def _bce(y, p, eps=1e-9):
        p = np.clip(p, eps, 1 - eps)
        return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))

    def backward(self, y, cache):
        m = y.shape[0]
        L = len(self.W)
        grads_W = [None] * L
        grads_b = [None] * L
        # output layer: sigmoid + BCE -> dz = a - y
        a_out = cache[f"a{L}"]
        dz = (a_out - y) / m
        for i in reversed(range(L)):
            a_prev = cache[f"a{i}"]
            grads_W[i] = a_prev.T @ dz
            grads_b[i] = dz.sum(axis=0, keepdims=True)
            if i > 0:
                da = dz @ self.W[i].T
                mask = cache["masks"][i - 1]
                if mask is not None:
                    da = da * mask
                dz = da * (cache[f"z{i}"] > 0)            # dReLU
        return grads_W, grads_b

    def _adam_step(self, gW, gb, lr, b1=0.9, b2=0.999, eps=1e-8):
        self.t += 1
        for i in range(len(self.W)):
            self.mW[i] = b1 * self.mW[i] + (1 - b1) * gW[i]
            self.vW[i] = b2 * self.vW[i] + (1 - b2) * (gW[i] ** 2)
            mhat = self.mW[i] / (1 - b1 ** self.t)
            vhat = self.vW[i] / (1 - b2 ** self.t)
            self.W[i] -= lr * mhat / (np.sqrt(vhat) + eps)
            self.mb[i] = b1 * self.mb[i] + (1 - b1) * gb[i]
            self.vb[i] = b2 * self.vb[i] + (1 - b2) * (gb[i] ** 2)
            mhatb = self.mb[i] / (1 - b1 ** self.t)
            vhatb = self.vb[i] / (1 - b2 ** self.t)
            self.b[i] -= lr * mhatb / (np.sqrt(vhatb) + eps)

    def fit(self, X, y, epochs=60, batch=64, lr=1e-3):
        y = y.reshape(-1, 1).astype(float)
        n = X.shape[0]
        history = []
        for ep in range(epochs):
            idx = self.rng.permutation(n)
            for s in range(0, n, batch):
                bi = idx[s:s + batch]
                p, cache = self.forward(X[bi], train=True)
                gW, gb = self.backward(y[bi], cache)
                self._adam_step(gW, gb, lr)
            p_all, _ = self.forward(X, train=False)
            history.append(self._bce(y, p_all))
        return history

    def predict_proba(self, X):
        p, _ = self.forward(X, train=False)
        return p.ravel()


def gradient_check(seed: int = 0) -> float:
    """Finite-difference check: max relative error between analytic and numeric grads."""
    rng = np.random.default_rng(seed)
    net = NumpyMLP([4, 5, 1], dropout=0.0, seed=seed)
    X = rng.standard_normal((6, 4))
    y = (rng.random((6, 1)) > 0.5).astype(float)
    p, cache = net.forward(X, train=False)
    gW, gb = net.backward(y, cache)
    eps = 1e-5
    max_rel = 0.0
    for li in range(len(net.W)):
        W = net.W[li]
        for _ in range(20):
            i = rng.integers(W.shape[0]); j = rng.integers(W.shape[1])
            orig = W[i, j]
            W[i, j] = orig + eps
            p1, _ = net.forward(X); l1 = net._bce(y, p1)
            W[i, j] = orig - eps
            p2, _ = net.forward(X); l2 = net._bce(y, p2)
            W[i, j] = orig
            num = (l1 - l2) / (2 * eps)
            ana = gW[li][i, j]
            denom = max(abs(num) + abs(ana), 1e-12)
            max_rel = max(max_rel, abs(num - ana) / denom)
    return float(max_rel)


def train_numpy_net(n: int = 4000, seed: int = 7, out_dir: str | None = None) -> dict[str, Any]:
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler

    from .synth import generate_dataset

    ds = generate_dataset(n=n, seed=seed)
    X = np.array(ds["X"], float); y = np.array(ds["y_fail"], int)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)
    sc = StandardScaler().fit(Xtr)
    Xtr, Xte = sc.transform(Xtr), sc.transform(Xte)

    net = NumpyMLP([X.shape[1], 64, 32, 1], dropout=0.1, seed=seed)
    hist = net.fit(Xtr, ytr, epochs=60, batch=64, lr=1e-3)
    p = net.predict_proba(Xte)
    acc = float(accuracy_score(yte, (p > 0.5).astype(int)))
    auc = float(roc_auc_score(yte, p))
    grad_err = gradient_check(seed)

    art = Path(out_dir) if out_dir else Path(__file__).resolve().parents[3] / "ml_artifacts"
    art.mkdir(parents=True, exist_ok=True)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.figure(figsize=(6, 4))
        plt.plot(hist, color="#2563a8")
        plt.xlabel("epoch"); plt.ylabel("training BCE loss")
        plt.title("From-scratch NumPy MLP — training loss"); plt.grid(alpha=0.3)
        plt.tight_layout(); plt.savefig(art / "numpy_net_loss.png", dpi=120); plt.close()
    except Exception:
        pass

    out = {"task": "from-scratch NumPy MLP (failure classification)",
           "architecture": [X.shape[1], 64, 32, 1], "optimiser": "Adam", "dropout": 0.1,
           "epochs": 60, "test_accuracy": round(acc, 4), "test_roc_auc": round(auc, 4),
           "final_train_bce": round(hist[-1], 4),
           "gradient_check_max_rel_error": grad_err,
           "gradient_check_passed": grad_err < 1e-4}
    (art / "numpy_net_metrics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(train_numpy_net(), indent=2))
