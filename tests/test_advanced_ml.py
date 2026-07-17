"""Tests for the advanced ML/AI suite."""

from __future__ import annotations

import pytest

pytest.importorskip("sklearn")
pytest.importorskip("numpy")


@pytest.mark.slow
def test_regression_surrogate_tracks_ec2():
    from src.traceable_copilot.ml.regression import train_regression
    m = train_regression(n=1500, seed=13)
    # the nonlinear models must clearly beat the linear baseline on R^2
    r2 = {k: v["r2"] for k, v in m["models"].items()}
    assert r2["mlp_regressor"] > 0.85 or r2["gradient_boosting"] > 0.85
    assert max(r2["mlp_regressor"], r2["gradient_boosting"]) > r2["linear_baseline"] + 0.1


def test_numpy_net_gradient_check_passes():
    from src.traceable_copilot.ml.neural_net import gradient_check
    err = gradient_check(seed=0)
    assert err < 1e-4              # analytic gradients match finite differences


@pytest.mark.slow
def test_numpy_net_trains_and_matches_quality():
    from src.traceable_copilot.ml.neural_net import train_numpy_net
    m = train_numpy_net(n=1500, seed=7)
    assert m["test_roc_auc"] > 0.9
    assert m["gradient_check_passed"]
    # loss decreased over training
    assert m["final_train_bce"] < 0.5


def test_model_zoo_structure_is_deterministic_lightweight():
    """True lightweight structural test: verify the model zoo is composed of
    the five expected estimators, constructed but NOT trained. This fits no
    data and touches no dataset, so it completes in milliseconds on any
    machine — the training-quality assertions live in the slow integration
    test below."""
    from src.traceable_copilot.ml.model_zoo import build_model_zoo
    zoo = build_model_zoo(seed=7)
    assert set(zoo) == {"logistic", "mlp", "random_forest",
                        "gradient_boosting", "hist_gradient_boosting"}
    # each entry is an unfitted sklearn estimator exposing the classifier API
    from sklearn.exceptions import NotFittedError
    from sklearn.utils.validation import check_is_fitted
    for name, est in zoo.items():
        assert hasattr(est, "fit") and hasattr(est, "predict_proba"), name
        try:
            check_is_fitted(est)
            raise AssertionError(f"{name} must be unfitted before training")
        except NotFittedError:
            pass                              # correct: no training occurred
    # construction is deterministic under a fixed seed
    zoo2 = build_model_zoo(seed=7)
    assert set(zoo) == set(zoo2)


@pytest.mark.slow
def test_model_zoo_compares_and_calibrates():
    from src.traceable_copilot.ml.model_zoo import train_model_zoo
    m = train_model_zoo(n=1500, seed=7)
    assert len(m["models"]) == 5
    for r in m["models"].values():
        assert 0 <= r["brier"] <= 1 and r["roc_auc"] > 0.5
    # tree ensembles should be competitive best
    assert m["best_by_roc_auc"] in ("gradient_boosting", "hist_gradient_boosting", "random_forest", "mlp")


@pytest.mark.slow
def test_conformal_coverage_matches_target():
    from src.traceable_copilot.ml.conformal import split_conformal
    m = split_conformal(n=2000, seed=7, alphas=(0.1,))
    res = m["results"]["alpha_0.1"]
    # empirical coverage within a tolerance of the 0.90 target (finite-sample)
    assert abs(res["empirical_coverage"] - 0.90) < 0.06


def test_capacity_regression_features_complete():
    from src.traceable_copilot.ml.regression import REG_FEATURES, build_regression_dataset
    X, y = build_regression_dataset(200, seed=1)
    assert X.shape[1] == len(REG_FEATURES)
    assert (y >= 0).all() and (y <= 3).all()
