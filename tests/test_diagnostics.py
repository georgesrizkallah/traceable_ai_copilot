"""Tests for the ML critical-appraisal diagnostics."""

from __future__ import annotations

import pytest

pytest.importorskip("sklearn")


def test_label_shuffle_collapses_to_chance():
    from src.traceable_copilot.ml.diagnostics import label_shuffle_test
    r = label_shuffle_test(n=1500, seed=7, repeats=3)
    assert r["real_label_auc"] > 0.85                      # real signal exists
    assert abs(r["shuffled_label_auc_mean"] - 0.5) < 0.12  # shuffled -> chance
    assert r["collapses_to_chance"]



@pytest.mark.slow
def test_learning_curve_monotone_test_auc_and_small_gap():
    from src.traceable_copilot.ml.diagnostics import learning_curve
    r = learning_curve(n=3000, seed=7, fractions=(0.1, 0.4, 1.0))
    aucs = [p["test_auc"] for p in r["points"]]
    assert aucs[-1] >= aucs[0] - 0.05                      # more data doesn't hurt
    assert r["final_generalisation_gap"] < 0.15            # not wildly over-fit



@pytest.mark.slow
def test_ablation_identifies_signal_carrying_group():
    from src.traceable_copilot.ml.diagnostics import feature_group_ablation
    r = feature_group_ablation(n=2000, seed=7)
    assert r["baseline_auc"] > 0.8
    # at least one group carries non-trivial signal
    assert any(v["auc_drop"] > 0.005 for v in r["ablations"].values())


def test_circularity_linear_recovers_most_signal():
    from src.traceable_copilot.ml.diagnostics import circularity_analysis
    r = circularity_analysis(n=2000, seed=7)
    # the honest point: a linear model already does well because labels are rule-based
    assert r["linear_auc"] > 0.85
    assert r["shallow_tree_auc"] > 0.75


def test_calibration_error_reported():
    from src.traceable_copilot.ml.diagnostics import expected_calibration_error
    r = expected_calibration_error(n=2000, seed=7)
    assert 0.0 <= r["expected_calibration_error"] < 0.3


def test_distribution_shift_degrades_or_holds():
    from src.traceable_copilot.ml.diagnostics import distribution_shift_test
    r = distribution_shift_test(n=2000, seed=7)
    assert r["in_distribution_auc"] > 0.85
    # shifted AUC should be reported (degradation is expected and is a stated limitation)
    assert r["shifted_auc"] is not None
