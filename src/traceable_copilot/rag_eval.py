"""v0.14 RAG retrieval and grounding evaluation."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .rag_grounding import build_finding_query, build_grounded_rag_report
from .rag_index import HybridRagIndex


def evaluate_retrieval_for_findings(results: dict[str, Any], index: HybridRagIndex, *, top_k: int = 5) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    total = 0
    recall = 0
    precision_sum = 0.0
    rr_sum = 0.0
    top1 = 0
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        for finding in result.get("findings", []):
            total += 1
            expected_rule = finding.get("rule_id")
            expected_clause = finding.get("clause_reference")
            hits = index.search(build_finding_query(finding), top_k=top_k)
            matched = []
            reciprocal_rank = 0.0
            for rank, hit in enumerate(hits, start=1):
                chunk = hit.get("chunk", {})
                ok = chunk.get("rule_id") == expected_rule or chunk.get("clause_reference") == expected_clause
                matched.append(bool(ok))
                if ok and reciprocal_rank == 0.0:
                    reciprocal_rank = 1.0 / rank
            hit_count = sum(matched)
            recall += 1 if hit_count else 0
            top1 += 1 if (matched[0] if matched else False) else 0
            precision_sum += hit_count / max(len(hits), 1)
            rr_sum += reciprocal_rank
            rows.append({
                "case": case_name,
                "finding_id": finding.get("finding_id"),
                "rule_id": expected_rule,
                "clause_reference": expected_clause,
                "hit_count": hit_count,
                "top1_correct": bool(matched[0]) if matched else False,
                "reciprocal_rank": round(reciprocal_rank, 4),
                "retrieved_chunk_ids": [h.get("chunk", {}).get("chunk_id") for h in hits],
            })
    return {
        "eval_version": "v0.14-rag-retrieval-eval",
        "top_k": top_k,
        "evaluated_findings": total,
        "recall_at_k": round(recall / max(total, 1), 4),
        "precision_at_k": round(precision_sum / max(total, 1), 4),
        "mrr": round(rr_sum / max(total, 1), 4),
        "top1_accuracy": round(top1 / max(total, 1), 4),
        "failure_count": sum(1 for r in rows if r["hit_count"] == 0),
        "rows": rows,
    }


def evaluate_question_set(question_set: list[dict[str, Any]], index: HybridRagIndex, *, top_k: int = 5) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    hits_total = 0
    for q in question_set:
        expected_refs = set(q.get("expected_clause_references", []))
        expected_rules = set(q.get("expected_rule_ids", []))
        hits = index.search(q.get("question", ""), top_k=top_k)
        retrieved_refs = {h.get("chunk", {}).get("clause_reference") for h in hits if h.get("chunk", {}).get("clause_reference")}
        retrieved_rules = {h.get("chunk", {}).get("rule_id") for h in hits if h.get("chunk", {}).get("rule_id")}
        ok = bool((expected_refs & retrieved_refs) or (expected_rules & retrieved_rules))
        hits_total += 1 if ok else 0
        rows.append({
            "question_id": q.get("question_id"),
            "question": q.get("question"),
            "expected_clause_references": sorted(expected_refs),
            "expected_rule_ids": sorted(expected_rules),
            "retrieved_clause_references": sorted(retrieved_refs),
            "retrieved_rule_ids": sorted(retrieved_rules),
            "passed": ok,
            "top_chunks": [h.get("chunk", {}).get("chunk_id") for h in hits],
        })
    return {
        "eval_version": "v0.14-rag-question-set-eval",
        "question_count": len(question_set),
        "pass_rate": round(hits_total / max(len(question_set), 1), 4),
        "rows": rows,
    }


def build_rag_scorecard(*, retrieval_eval: dict[str, Any], question_eval: dict[str, Any], grounded_report: dict[str, Any], index_manifest: dict[str, Any]) -> dict[str, Any]:
    score = 0.0
    score += 30 * retrieval_eval.get("recall_at_k", 0)
    score += 20 * retrieval_eval.get("mrr", 0)
    score += 15 * question_eval.get("pass_rate", 0)
    score += 20 * grounded_report.get("avg_groundedness_score", 0)
    score += 10 if grounded_report.get("unsupported_claim_count", 1) == 0 else 5
    score += 5 if index_manifest.get("chunk_count", 0) >= 50 else 3
    status = "rag_max_ready_for_controlled_pilot" if score >= 90 else "rag_pilot_candidate" if score >= 80 else "rag_needs_work"
    return {
        "scorecard_version": "v0.14-rag-max-scorecard",
        "rag_score": round(score, 1),
        "status": status,
        "retrieval_recall_at_k": retrieval_eval.get("recall_at_k"),
        "retrieval_mrr": retrieval_eval.get("mrr"),
        "question_pass_rate": question_eval.get("pass_rate"),
        "avg_groundedness_score": grounded_report.get("avg_groundedness_score"),
        "unsupported_claim_count": grounded_report.get("unsupported_claim_count"),
        "index_hash": index_manifest.get("index_hash"),
        "recommendation": "Use this RAG layer as evidence retrieval and explanation support only; deterministic rules remain the decision engine.",
    }


def analyze_rag_corpus(chunks: list[dict[str, Any]]) -> dict[str, Any]:
    by_type = Counter(c.get("source_type", "unknown") for c in chunks)
    by_rule = Counter(c.get("rule_id", "missing") for c in chunks)
    token_counts = [int(c.get("token_count", 0) or 0) for c in chunks]
    return {
        "analysis_version": "v0.14-rag-corpus-analysis",
        "chunk_count": len(chunks),
        "source_type_counts": dict(sorted(by_type.items())),
        "rules_with_chunks": len([k for k in by_rule if k != "missing"]),
        "min_tokens": min(token_counts) if token_counts else 0,
        "max_tokens": max(token_counts) if token_counts else 0,
        "avg_tokens": round(sum(token_counts) / max(len(token_counts), 1), 2),
        "chunk_quality_controls": [
            "stable chunk IDs",
            "source type metadata",
            "rule ID metadata",
            "clause reference metadata",
            "demo legal-status warning",
            "hashable reproducibility manifest",
        ],
    }


def evaluate_grounding_for_case(findings: list[dict[str, Any]], index: HybridRagIndex, *, limit: int = 8) -> dict[str, Any]:
    return build_grounded_rag_report(findings, index=index, limit=limit)
