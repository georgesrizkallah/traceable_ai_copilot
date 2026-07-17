"""Tests for the rigorous-evaluation improvements: expanded benchmark, faithfulness
(anti-hallucination) evaluation, and reproducibility."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


# Module-scoped fixtures: the benchmark and faithfulness evaluations are
# regenerated ONCE and shared across the assertions below, instead of each
# test re-running the full evaluation. This removes the repeated evaluation
# regeneration that made the non-slow suite compound on slow machines. The
# bit-for-bit reproducibility test deliberately does NOT use these fixtures —
# it must call the evaluators directly to compare fresh regenerations.
import pytest


@pytest.fixture(scope="module")
def benchmark():
    from src.traceable_copilot.benchmark_eval import evaluate_benchmark
    return evaluate_benchmark()


@pytest.fixture(scope="module")
def faithfulness():
    from src.traceable_copilot.faithfulness_eval import evaluate_faithfulness
    return evaluate_faithfulness()


# ----------------------------------------------------------------- expanded benchmark
def test_benchmark_has_at_least_25_cases():
    cases = list((ROOT / "data" / "cases").glob("*.json"))
    assert len(cases) >= 25


def test_benchmark_metrics_strong_with_negative_controls(benchmark):
    r = benchmark
    assert r["n_cases"] >= 25
    o = r["overall"]
    assert o["recall"] > 0.9 and o["precision"] > 0.9 and o["f1"] > 0.9
    # negative controls must produce no false alarms
    nc = r["negative_controls"]
    assert nc["count"] >= 3 and nc["clean"] == nc["count"]


def test_benchmark_tiers_present_and_strong(benchmark):
    r = benchmark
    tiers = r["by_tier"]
    assert {"easy", "medium", "hard"} <= set(tiers)
    # the authored tiers (clean ground truth) should score perfectly
    for t in ("easy", "medium", "hard"):
        assert tiers[t]["f1"] >= 0.95


def test_benchmark_confusion_is_per_check_type(benchmark):
    conf = benchmark["per_check_type_confusion"]
    assert "min_room_area" in conf
    for v in conf.values():
        assert set(v) >= {"tp", "fp", "fn", "precision", "recall", "f1"}


# ----------------------------------------------------------------- faithfulness
def test_faithfulness_score_high_and_metric_has_teeth(faithfulness):
    r = faithfulness
    assert r["explanations_assessed"] > 100
    assert r["faithfulness_score"] > 0.9
    ac = r["adversarial_control"]
    # the metric must reject a fabricated explanation and accept a genuine one
    assert ac["metric_has_teeth"]
    assert ac["genuine_explanation_passes"]
    assert ac["fabricated_explanation_rejected"]


def test_faithfulness_rejects_fabricated_clause_and_number():
    from src.traceable_copilot.faithfulness_eval import _load_clause_index, assess_finding
    idx = _load_clause_index()
    bad = {"finding_id": "X", "clause_reference": "FAKE-9000",
           "measured_value": 6.5, "required_value": 9.0,
           "explanation": {"answer": "Section 9000 requires 42.0 m2."}}
    a = assess_finding(bad, idx)
    assert a["grounded"] is False
    assert (a["citation_valid"] is False) or (a["numeric_grounded"] is False)


def test_faithfulness_accepts_grounded_explanation():
    from src.traceable_copilot.faithfulness_eval import _load_clause_index, assess_finding
    idx = _load_clause_index()
    ref = next(iter(idx))
    good = {"finding_id": "Y", "clause_reference": ref,
            "measured_value": 6.5, "required_value": 9.0,
            "explanation": {"answer": "Measured 6.50 m2 against required 9.00 m2."}}
    assert assess_finding(good, idx)["grounded"] is True


# ----------------------------------------------------------------- reproducibility
def test_reproducibility_lock_exists_and_records_env():
    lock = ROOT / "reproducibility_lock.json"
    assert lock.exists()
    d = json.loads(lock.read_text())
    assert "deterministic_artifact_hashes" in d
    assert "seeds" in d and "package_versions" in d and "python" in d


@pytest.mark.slow
def test_deterministic_artifacts_are_bit_for_bit_reproducible():
    # regenerate the deterministic evaluation artifacts and confirm hashes are stable
    import hashlib

    from src.traceable_copilot.benchmark_eval import evaluate_benchmark
    from src.traceable_copilot.faithfulness_eval import evaluate_faithfulness

    def sha(p):
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    evaluate_benchmark(); h1b = sha(ROOT / "evaluation" / "benchmark_report.json")
    evaluate_faithfulness(); h1f = sha(ROOT / "evaluation" / "faithfulness_report.json")
    evaluate_benchmark(); h2b = sha(ROOT / "evaluation" / "benchmark_report.json")
    evaluate_faithfulness(); h2f = sha(ROOT / "evaluation" / "faithfulness_report.json")
    assert h1b == h2b           # benchmark report reproduces exactly
    assert h1f == h2f           # faithfulness report reproduces exactly
