"""v0.15 RAG platform-grade pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .loader import save_json
from .rag_answer_engine import answer_question_set
from .rag_citation_graph import build_citation_graph, summarize_citation_graph
from .rag_corpus import build_rag_corpus
from .rag_dataset import build_hard_negative_sets, build_qrels_from_findings, build_rag_dataset_card
from .rag_index import build_hybrid_index
from .rag_observability import build_rag_observability_report, build_v15_scorecard
from .rag_pipeline import advanced_retrieve_for_findings
from .rag_safety import build_rag_safety_case, detect_threshold_contradictions, scan_corpus_for_injection, verify_answer_citation_contract


def _all_findings(results: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, result in results.items():
        if name.startswith("_"):
            continue
        rows.extend(result.get("findings", []))
    return rows


def write_v15_outputs(*, root: Path, results: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    chunks = build_rag_corpus(rules, clauses, max_tokens=70)
    index = build_hybrid_index(chunks)
    findings = _all_findings(results)

    advanced_eval = advanced_retrieve_for_findings(findings, index=index, limit=60)
    save_json(advanced_eval, out / "v15_advanced_retrieval_traces.json")

    graph = build_citation_graph(results, chunks, index, max_findings=80)
    save_json(graph, out / "v15_rag_citation_graph.json")
    graph_summary = summarize_citation_graph(graph)
    save_json(graph_summary, out / "v15_rag_citation_graph_summary.json")

    injection_scan = scan_corpus_for_injection(chunks)
    save_json(injection_scan, out / "v15_rag_prompt_injection_scan.json")
    contradiction_scan = detect_threshold_contradictions(chunks)
    save_json(contradiction_scan, out / "v15_rag_contradiction_scan.json")

    question_path = root / "data" / "rag_question_set.json"
    question_set = []
    if question_path.exists():
        import json
        question_set = json.loads(question_path.read_text(encoding="utf-8"))
    answer_set = answer_question_set(question_set, index)
    answer_contract = verify_answer_citation_contract(answer_set.get("answers", []))
    save_json(answer_contract, out / "v15_answer_citation_contract.json")

    safety_case = build_rag_safety_case(
        injection_scan=injection_scan,
        contradiction_scan=contradiction_scan,
        answer_contract=answer_contract,
    )
    save_json(safety_case, out / "v15_rag_safety_case.json")

    qrels = build_qrels_from_findings(results)
    hard_negatives = build_hard_negative_sets(qrels, chunks, negatives_per_query=3)
    dataset_card = build_rag_dataset_card(qrels, hard_negatives)
    save_json(qrels, out / "v15_rag_qrels_dataset.json")
    save_json(hard_negatives, out / "v15_rag_hard_negative_set.json")
    save_json(dataset_card, out / "v15_rag_dataset_card.json")

    observability = build_rag_observability_report(
        advanced_eval=advanced_eval,
        graph_summary=graph_summary,
        safety_case=safety_case,
        qrels=qrels,
    )
    save_json(observability, out / "v15_rag_observability_report.json")

    scorecard = build_v15_scorecard(
        advanced_eval=advanced_eval,
        graph_summary=graph_summary,
        safety_case=safety_case,
        answer_contract=answer_contract,
        observability=observability,
    )
    save_json(scorecard, out / "v15_rag_platform_grade_scorecard.json")

    return {
        "advanced_eval": advanced_eval,
        "citation_graph": graph,
        "graph_summary": graph_summary,
        "injection_scan": injection_scan,
        "contradiction_scan": contradiction_scan,
        "answer_contract": answer_contract,
        "safety_case": safety_case,
        "qrels": qrels,
        "hard_negatives": hard_negatives,
        "dataset_card": dataset_card,
        "observability": observability,
        "scorecard": scorecard,
    }
