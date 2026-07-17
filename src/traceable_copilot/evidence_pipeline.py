"""v0.16 frontier-grade RAG/compliance platform pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .agentic_bim_os import build_connector_manifest
from .citation_contracts import build_rag_hallucination_firewall, build_span_citation_contract
from .clause_rule_compiler import compile_rule_candidates
from .evidence_lattice import build_evidence_lattice
from .frontier_scorecard import build_frontier_scorecard
from .loader import load_json, save_json
from .future_work_context import build_frontier_matrix
from .multi_corpus_rag import build_overlay_conflict_report, build_source_change_impact, diff_corpora, make_versioned_corpus, simulate_next_rulepack_version
from .rag_answer_engine import answer_question_set
from .rag_corpus import build_rag_corpus
from .rag_index import build_hybrid_index
from .rag_pipeline import advanced_retrieve_for_findings


def _all_findings(results: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, result in results.items():
        if name.startswith("_"):
            continue
        rows.extend(result.get("findings", []))
    return rows


def write_v16_outputs(*, root: Path, results: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    chunks = build_rag_corpus(rules, clauses, max_tokens=70)
    index = build_hybrid_index(chunks)
    findings = _all_findings(results)
    advanced_eval = advanced_retrieve_for_findings(findings, index=index, limit=90)

    frontier_matrix = build_frontier_matrix()
    save_json(frontier_matrix, out / "v16_market_frontier_matrix.json")

    lattice = build_evidence_lattice(results, advanced_eval)
    save_json(lattice, out / "v16_evidence_lattice.json")

    compiler = compile_rule_candidates(chunks)
    save_json(compiler, out / "v16_clause_to_rule_candidates.json")

    old_corpus = make_versioned_corpus(chunks, corpus_id="demo_aec_code_corpus", version="2026.0", jurisdiction="demo-global")
    new_corpus = simulate_next_rulepack_version(make_versioned_corpus(chunks, corpus_id="demo_aec_code_corpus", version="2026.1", jurisdiction="demo-global"))
    corpus_diff = diff_corpora(old_corpus, new_corpus)
    save_json(corpus_diff, out / "v16_multi_corpus_diff.json")

    mena_overlay = make_versioned_corpus(simulate_next_rulepack_version(chunks), corpus_id="mena_overlay_demo", version="2026.1-MENA", jurisdiction="demo-mena")
    overlay = build_overlay_conflict_report([old_corpus, mena_overlay])
    save_json(overlay, out / "v16_overlay_conflict_report.json")

    impact = build_source_change_impact(corpus_diff, findings)
    save_json(impact, out / "v16_source_change_impact.json")

    span_contract = build_span_citation_contract(advanced_eval)
    save_json(span_contract, out / "v16_span_citation_contract.json")

    question_path = root / "data" / "rag_question_set.json"
    question_set = load_json(question_path) if question_path.exists() else []
    answer_set = answer_question_set(question_set, index)
    firewall = build_rag_hallucination_firewall(answer_set, advanced_eval)
    save_json(firewall, out / "v16_rag_hallucination_firewall.json")

    connector_manifest = build_connector_manifest()
    save_json(connector_manifest, out / "v16_connector_manifest.json")

    v15_scorecard = {}
    v15_path = out / "v15_rag_platform_grade_scorecard.json"
    if v15_path.exists():
        v15_scorecard = load_json(v15_path)
    scorecard = build_frontier_scorecard(
        frontier_matrix=frontier_matrix,
        lattice=lattice,
        compiler=compiler,
        span_contract=span_contract,
        source_impact=impact,
        connector_manifest=connector_manifest,
        v15_scorecard=v15_scorecard,
    )
    save_json(scorecard, out / "v16_frontier_scorecard.json")

    return {
        "frontier_matrix": frontier_matrix,
        "evidence_lattice": lattice,
        "compiler": compiler,
        "corpus_diff": corpus_diff,
        "overlay": overlay,
        "impact": impact,
        "span_contract": span_contract,
        "firewall": firewall,
        "connector_manifest": connector_manifest,
        "scorecard": scorecard,
    }
