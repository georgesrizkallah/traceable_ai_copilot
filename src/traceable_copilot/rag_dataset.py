"""v0.15 RAG evaluation dataset generation."""

from __future__ import annotations

from typing import Any

from .rag_corpus import stable_hash
from .rag_grounding import build_finding_query


def build_qrels_from_findings(results: dict[str, Any]) -> dict[str, Any]:
    qrels = []
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        for finding in result.get("findings", []):
            qid = f"qrel:{case_name}:{finding.get('finding_id')}"
            qrels.append({
                "query_id": qid,
                "query": build_finding_query(finding),
                "expected_rule_id": finding.get("rule_id"),
                "expected_clause_reference": finding.get("clause_reference"),
                "positive_relevance": 2,
                "case": case_name,
                "finding_id": finding.get("finding_id"),
            })
    return {
        "dataset_version": "v0.15-rag-qrels-from-findings",
        "query_count": len(qrels),
        "qrels_hash": stable_hash(qrels, 20),
        "qrels": qrels,
    }


def build_hard_negative_sets(qrels: dict[str, Any], chunks: list[dict[str, Any]], *, negatives_per_query: int = 3) -> dict[str, Any]:
    by_rule: dict[str, list[dict[str, Any]]] = {}
    for c in chunks:
        by_rule.setdefault(str(c.get("rule_id")), []).append(c)
    all_chunks = list(chunks)
    rows = []
    for q in qrels.get("qrels", []):
        expected = q.get("expected_rule_id")
        negs = [
            {"chunk_id": c.get("chunk_id"), "rule_id": c.get("rule_id"), "clause_reference": c.get("clause_reference")}
            for c in all_chunks
            if c.get("rule_id") != expected and c.get("chunk_id")
        ][:negatives_per_query]
        rows.append({"query_id": q.get("query_id"), "expected_rule_id": expected, "hard_negatives": negs})
    return {
        "dataset_version": "v0.15-rag-hard-negative-set",
        "query_count": len(rows),
        "negatives_per_query": negatives_per_query,
        "hard_negative_hash": stable_hash(rows, 20),
        "rows": rows,
    }


def build_rag_dataset_card(qrels: dict[str, Any], hard_negatives: dict[str, Any]) -> dict[str, Any]:
    return {
        "dataset_card_version": "v0.15-rag-eval-dataset-card",
        "dataset_name": "CodeTrace AI Demo RAG Qrels v0.15",
        "intended_use": "Evaluate retrieval grounding for deterministic compliance findings; not a legal-code benchmark.",
        "query_count": qrels.get("query_count"),
        "hard_negative_rows": hard_negatives.get("query_count"),
        "known_limitations": [
            "Demo rulepack only; not official code text.",
            "Small synthetic benchmark; requires external professional validation before commercialization.",
            "Dependency-free semantic proxy should be replaced or complemented by production embeddings in commercial deployment.",
        ],
        "reproducibility_hash": stable_hash({"qrels": qrels.get("qrels_hash"), "hard_negatives": hard_negatives.get("hard_negative_hash")}, 20),
    }
