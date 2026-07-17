"""v0.16 frontier scorecard."""

from __future__ import annotations

from typing import Any

from .rag_corpus import stable_hash


def build_frontier_scorecard(*, frontier_matrix: dict[str, Any], lattice: dict[str, Any], compiler: dict[str, Any], span_contract: dict[str, Any], source_impact: dict[str, Any], connector_manifest: dict[str, Any], v15_scorecard: dict[str, Any] | None = None) -> dict[str, Any]:
    v15_score = float((v15_scorecard or {}).get("rag_platform_score", 0) or 0)
    frontier_ratio = frontier_matrix.get("frontier_implementation_ratio", 0)
    support_coverage = lattice.get("metrics", {}).get("support_coverage", 0)
    dense_support = lattice.get("metrics", {}).get("dense_support_ratio", 0)
    compiler_candidates = compiler.get("candidate_count", 0)
    span_rate = span_contract.get("grounded_span_rate", 0)
    changed_impact = source_impact.get("impacted_finding_count", 0)
    connector_count = len(connector_manifest.get("connectors", []))
    tool_count = len(connector_manifest.get("tool_contracts", []))
    score = (
        min(v15_score, 100) * 0.22
        + 100 * frontier_ratio * 0.18
        + 100 * support_coverage * 0.18
        + 100 * dense_support * 0.10
        + 100 * span_rate * 0.14
        + min(compiler_candidates * 4, 100) * 0.08
        + min((connector_count + tool_count) * 8, 100) * 0.06
        + (100 if changed_impact >= 1 else 70) * 0.04
    )
    status = "frontier_pilot_candidate" if score >= 92 else "strong_but_needs_external_benchmark"
    return {
        "scorecard_version": "v0.16-frontier-benchmark-scorecard",
        "frontier_score": round(score, 1),
        "status": status,
        "important_caveat": "The prototype can be positioned beyond public generic AI/code-chat workflows on traceability dimensions, but market superiority must be validated in real pilot benchmarks against current tools.",
        "inputs": {
            "v15_rag_platform_score": v15_score,
            "frontier_implementation_ratio": frontier_ratio,
            "lattice_support_coverage": support_coverage,
            "lattice_dense_support_ratio": dense_support,
            "span_grounded_rate": span_rate,
            "compiled_rule_candidate_count": compiler_candidates,
            "impacted_findings_from_source_change": changed_impact,
            "connector_count": connector_count,
            "agent_tool_contract_count": tool_count,
        },
        "next_external_validation": [
            "Head-to-head pilot on one real schematic project against manual review baseline.",
            "Compare retrieval/citation quality against generic AI assistant answers.",
            "Run one Forma/Revit/IFC connector proof of concept with real model elements.",
            "Replace demo rulepack with professionally reviewed mini rulepack.",
        ],
        "score_hash": stable_hash({"score": score, "frontier": frontier_matrix.get("matrix_hash"), "lattice": lattice.get("lattice_hash")}, 20),
    }
