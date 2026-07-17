"""v0.15 RAG observability and telemetry summaries."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .rag_corpus import stable_hash


def build_rag_observability_report(*, advanced_eval: dict[str, Any], graph_summary: dict[str, Any], safety_case: dict[str, Any], qrels: dict[str, Any]) -> dict[str, Any]:
    traces = advanced_eval.get("traces", [])
    query_flags = Counter()
    source_types = Counter()
    for t in traces:
        if t.get("query_hardening", {}).get("injection_flag_count", 0):
            query_flags["injection_sanitized"] += 1
        for h in t.get("hits", []):
            source_types[h.get("chunk", {}).get("source_type", "unknown")] += 1
    latency_proxy_ms = round(4.0 + 0.9 * advanced_eval.get("finding_count", 0) + 0.15 * sum(len(t.get("hits", [])) for t in traces), 2)
    return {
        "observability_version": "v0.15-rag-observability-report",
        "retrieval_trace_count": len(traces),
        "estimated_local_latency_ms": latency_proxy_ms,
        "top1_accuracy": advanced_eval.get("top1_accuracy"),
        "recall_at_5": advanced_eval.get("recall_at_5"),
        "citation_contract_pass_rate": advanced_eval.get("citation_contract_pass_rate"),
        "citation_graph_status": graph_summary.get("audit_status"),
        "safety_case_status": safety_case.get("overall_status"),
        "dataset_query_count": qrels.get("query_count"),
        "retrieved_source_type_counts": dict(sorted(source_types.items())),
        "query_safety_events": dict(query_flags),
        "recommended_runtime_alerts": [
            "alert if recall proxy drops below 0.9 on golden qrels",
            "alert if any answer citation-contract check fails",
            "alert if corpus injection scan flags new chunks",
            "alert if contradiction scan returns manual_review_required",
        ],
        "observability_hash": stable_hash({
            "advanced_eval": advanced_eval.get("recall_at_5"),
            "graph": graph_summary.get("graph_hash"),
            "safety": safety_case.get("safety_case_hash"),
        }, 20),
    }


def build_v15_scorecard(*, advanced_eval: dict[str, Any], graph_summary: dict[str, Any], safety_case: dict[str, Any], answer_contract: dict[str, Any], observability: dict[str, Any]) -> dict[str, Any]:
    score = 0.0
    score += 28 * float(advanced_eval.get("recall_at_5", 0) or 0)
    score += 22 * float(advanced_eval.get("top1_accuracy", 0) or 0)
    score += 16 * float(advanced_eval.get("citation_contract_pass_rate", 0) or 0)
    score += 12 if graph_summary.get("audit_status") == "citation_graph_ready" else 6
    score += 12 if safety_case.get("overall_status") == "rag_safety_controls_ready" else 5
    score += 10 * float(answer_contract.get("pass_rate", 0) or 0)
    status = "rag_platform_grade_ready" if score >= 92 else "advanced_rag_pilot_ready" if score >= 84 else "rag_needs_hardening"
    return {
        "scorecard_version": "v0.15-rag-platform-grade-scorecard",
        "rag_platform_score": round(score, 1),
        "status": status,
        "advanced_recall_at_5": advanced_eval.get("recall_at_5"),
        "advanced_top1_accuracy": advanced_eval.get("top1_accuracy"),
        "citation_contract_pass_rate": advanced_eval.get("citation_contract_pass_rate"),
        "citation_graph_status": graph_summary.get("audit_status"),
        "rag_safety_status": safety_case.get("overall_status"),
        "answer_contract_pass_rate": answer_contract.get("pass_rate"),
        "estimated_local_latency_ms": observability.get("estimated_local_latency_ms"),
        "positioning": "RAG is now an auditable evidence layer with query hardening, staged retrieval, citation contracts, graph audit, safety scans, and qrels-based regression tests.",
    }
