"""Performance-benchmark tests and light smoke tests.

The performance suite is asserted for sanity (positive latencies, near-linear
scaling, and — critically — that the two optimisations did not change output).
"""

from __future__ import annotations

import pytest

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.slow
def test_review_latency_is_reasonable():
    from src.traceable_copilot.perf_benchmark import benchmark_reviews
    r = benchmark_reviews(repeats=5)
    assert r, "no demos benchmarked"
    for name, t in r.items():
        assert t["mean_ms"] > 0
        assert t["throughput_reviews_per_s"] > 0
        # a schematic review should be interactive (well under a second on this corpus)
        assert t["mean_ms"] < 2000


@pytest.mark.slow
def test_review_scales_near_linearly_in_findings():
    from src.traceable_copilot.perf_benchmark import scaling_curve
    sc = scaling_curve()
    assert len(sc["points"]) >= 3
    # findings grow with the design; per-finding cost should not blow up super-linearly
    assert sc["ms_per_finding_growth_ratio"] is None or sc["ms_per_finding_growth_ratio"] < 2.0


def test_retrieval_search_is_fast():
    from src.traceable_copilot.perf_benchmark import benchmark_retrieval
    r = benchmark_retrieval(repeats=30)
    if "mean_ms" in r:
        assert r["mean_ms"] < 50          # sub-50ms per query on the demo corpus
        assert r["corpus_size"] > 0


def test_optimizations_preserve_retrieval_output():
    # the union-free Jaccard must equal the set-union definition exactly
    from src.traceable_copilot.rag_index import _jaccard
    a = {"abc", "bcd", "cde", "def"}
    b = {"bcd", "cde", "xyz"}
    expected = len(a & b) / len(a | b)
    assert abs(_jaccard(a, b) - expected) < 1e-12
    assert _jaccard(set(), b) == 0.0
    assert _jaccard(a, set()) == 0.0


def test_precomputed_index_structures_match_on_the_fly():
    # the precomputed per-doc counts must equal a fresh Counter over the same tokens
    from collections import Counter

    from src.traceable_copilot.loader import load_json
    from src.traceable_copilot.rag_corpus import RagCorpusBuilder
    from src.traceable_copilot.rag_index import HybridRagIndex

    rules = load_json(str(ROOT / "data" / "rules.json"))
    clauses = load_json(str(ROOT / "data" / "clause_bank.json"))
    rules = rules if isinstance(rules, list) else rules.get("rules", [])
    clauses = clauses if isinstance(clauses, list) else clauses.get("clauses", [])
    idx = HybridRagIndex(RagCorpusBuilder().build(rules, clauses))
    for i in range(min(5, len(idx.chunks))):
        assert idx.doc_counts[i] == Counter(idx.doc_tokens[i])
        assert idx.doc_text_token_sets[i] == set(idx.doc_tokens[i])


def test_retrieval_smoke_search_returns_hits():
    from src.traceable_copilot.loader import load_json
    from src.traceable_copilot.rag_corpus import RagCorpusBuilder
    from src.traceable_copilot.rag_index import HybridRagIndex

    rules = load_json(str(ROOT / "data" / "rules.json"))
    clauses = load_json(str(ROOT / "data" / "clause_bank.json"))
    rules = rules if isinstance(rules, list) else rules.get("rules", [])
    clauses = clauses if isinstance(clauses, list) else clauses.get("clauses", [])
    idx = HybridRagIndex(RagCorpusBuilder().build(rules, clauses))
    out = idx.search("minimum room area office", top_k=3)
    assert isinstance(out, list) and len(out) >= 1
