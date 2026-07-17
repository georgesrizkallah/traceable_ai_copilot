"""Tests for the ML layer. Skipped cleanly where scientific stack is absent."""

from __future__ import annotations

import pytest

pytest.importorskip("sklearn")
pytest.importorskip("numpy")


def test_dataset_is_balanced_and_engine_labelled():
    from src.traceable_copilot.ml.synth import generate_dataset

    ds = generate_dataset(n=600, seed=7)
    rate = sum(ds["y_fail"]) / ds["n"]
    assert 0.25 < rate < 0.75              # balanced, not trivial
    assert len(ds["X"][0]) == len(ds["feature_names"])



@pytest.mark.slow
def test_supervised_mlp_learns_and_beats_chance():
    from src.traceable_copilot.ml.train_supervised import train_supervised

    m = train_supervised(n=800, seed=7, make_plots=False)
    assert m["mlp"]["roc_auc"] > 0.8       # clearly better than chance (0.5)
    assert m["mlp"]["f1"] > 0.7
    # learning curve rises (more data -> better validation F1)
    if m["learning_curve"]:
        vf = m["learning_curve"]["val_f1"]
        assert vf[-1] >= vf[0]



@pytest.mark.slow
def test_unsupervised_detects_out_of_distribution():
    from src.traceable_copilot.ml.anomaly import train_unsupervised

    m = train_unsupervised(n=800, seed=7, make_plots=False)
    a = m["anomaly_detection"]
    assert a["injected_anomaly_detection_rate"] > 0.5
    assert a["normal_flagged_rate"] < 0.15       # close to contamination



@pytest.mark.slow
def test_retriever_semantic_helps_on_hard_queries():
    from src.traceable_copilot.ml.retriever import train_retriever

    m = train_retriever(seed=7)
    hard = m["hard_paraphrased_queries"]
    # Semantic retrieval should be at least as good as lexical BM25 on paraphrases.
    assert hard["tfidf"]["mrr"] >= hard["bm25"]["mrr"]
    assert m["overall"]["learned"]["recall@3"] > 0.8



@pytest.mark.slow
def test_rl_triage_beats_random_and_approaches_oracle():
    from src.traceable_copilot.ml.triage_rl import train_triage_policy

    m = train_triage_policy(episodes=800, seed=7, make_plots=False)
    assert m["final_learned_norm_return"] > m["random_norm_return"]
    assert m["final_learned_norm_return"] > 0.9    # near oracle
    # it should learn to weight risk positively
    assert m["policy_weights"]["risk"] > 0


def test_building_dataset_is_balanced_across_typologies():
    from src.traceable_copilot.ml.building_synth import generate_building_dataset

    ds = generate_building_dataset(n=600, seed=11)
    rate = sum(ds["y_fail"]) / ds["n"]
    assert 0.25 < rate < 0.75
    assert len(ds["X"][0]) == len(ds["feature_names"])
    # multiple disciplines appear as the worst-affected across the corpus
    assert len({d for d in ds["y_discipline"] if d != "none"}) >= 3


@pytest.mark.slow
def test_building_model_robust_under_cross_validation():
    from src.traceable_copilot.ml.train_building import train_building_model

    m = train_building_model(n=1200, seed=11)
    cv = m["cv_mlp"]
    assert cv["roc_auc_mean"] > 0.85
    assert cv["roc_auc_std"] < 0.05            # low variance -> robust, not a lucky split
    assert m["test_point"]["roc_auc"] > 0.85


def test_typologies_cover_all_disciplines_inputs():
    from src.traceable_copilot.ml.typologies import TYPOLOGIES, TYPOLOGY_NAMES

    assert len(TYPOLOGY_NAMES) >= 8
    # at least one water-retaining typology and varied room programmes
    assert any(t.get("members", {}).get("water_retaining") for t in TYPOLOGIES.values())
    uses = {u for t in TYPOLOGIES.values() for (u, *_rest) in t["rooms"]}
    assert {"office", "corridor", "electrical"} <= uses
