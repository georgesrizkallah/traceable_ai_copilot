"""Tests for the advanced ML components: the from-scratch graph neural network and
the advantage actor-critic triage agent. These assert the properties that make the
methods defensible — correct gradients, a real graph uplift over the ablation, and a
genuine variance reduction from the learned baseline — not merely that code runs.
"""

from __future__ import annotations

import pytest

np = pytest.importorskip("numpy")


def test_gcn_gradient_check_passes():
    from src.traceable_copilot.ml.graph_nn import gradient_check
    assert gradient_check(seed=0) < 1e-4



@pytest.mark.slow
def test_gcn_beats_graph_removed_ablation():
    from src.traceable_copilot.ml.graph_nn import train_graph_nn
    r = train_graph_nn(n_train=160, n_test=60, seed=7, epochs=30)
    assert r["graph_model"]["test_auc"] > r["ablation_no_graph_mlp"]["test_auc"]
    assert r["graph_uplift_auc"] > 0.08
    assert r["gradient_check_passed"]


def test_gcn_normalised_adjacency_is_symmetric():
    from src.traceable_copilot.ml.graph_nn import _normalise_adj
    A = np.array([[0, 1, 0], [1, 0, 1], [0, 1, 0]], dtype=float)
    A_hat = _normalise_adj(A)
    assert np.allclose(A_hat, A_hat.T)
    assert np.all(np.diag(A_hat) > 0)



@pytest.mark.slow
def test_actor_critic_recovers_near_oracle_ordering():
    from src.traceable_copilot.ml.triage_actor_critic import train_actor_critic
    r = train_actor_critic(episodes=2500, seed=7)
    assert r["final_learned_norm_return"] > 0.9
    assert r["final_learned_norm_return"] > r["random_norm_return"] + 0.1



@pytest.mark.slow
def test_actor_critic_learned_baseline_reduces_variance():
    from src.traceable_copilot.ml.triage_actor_critic import train_actor_critic
    r = train_actor_critic(episodes=3000, seed=7)
    assert r["variance_reduction_fraction"] > 0.3



@pytest.mark.slow
def test_actor_critic_reports_explicit_mdp():
    from src.traceable_copilot.ml.triage_actor_critic import train_actor_critic
    r = train_actor_critic(episodes=500, seed=1)
    for key in ("state", "action", "reward", "return"):
        assert key in r["mdp"]
