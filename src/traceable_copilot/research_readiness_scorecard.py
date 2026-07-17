"""Deep-tech readiness scorecard for incubator/investor review."""

from __future__ import annotations

from typing import Any


def build_research_readiness_scorecard(*, benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], knowledge_graph: dict[str, Any], sensitivity: dict[str, Any], tenant_governance: dict[str, Any]) -> dict[str, Any]:
    recall = float(benchmark.get("rule_recall", 0) or 0)
    precision = float(benchmark.get("rule_precision", 0) or 0)
    trace_raw = float(conformance.get("portfolio_traceability_score", conformance.get("traceability_score", 0)) or 0)
    trace = trace_raw / 100.0 if trace_raw > 1 else trace_raw
    guard_raw = float(guardrails.get("overall_pass_rate", guardrails.get("pass_rate", guardrails.get("release_ready_ratio", 0))) or 0)
    guard = guard_raw / 100.0 if guard_raw > 1 else guard_raw
    graph_density = float(knowledge_graph.get("trace_density", 0) or 0)
    volatility = float(sensitivity.get("volatility_index", 0) or 0)
    tenant_scores = [float(t.get("readiness_score", 0) or 0) for t in tenant_governance.get("tenant_readiness", [])]
    tenant_avg = sum(tenant_scores) / len(tenant_scores) if tenant_scores else 0

    technical = round(100 * (0.30 * recall + 0.20 * precision + 0.25 * trace + 0.15 * guard + 0.10 * graph_density), 1)
    enterprise = round(tenant_avg, 1)
    risk_penalty = round(min(20.0, volatility * 25), 1)
    overall = round(max(0, min(100, 0.65 * technical + 0.35 * enterprise - risk_penalty)), 1)

    return {
        "scorecard_version": "deeptech-readiness-v0.7",
        "overall_score": overall,
        "technical_readiness_score": technical,
        "enterprise_readiness_score": enterprise,
        "sensitivity_risk_penalty": risk_penalty,
        "component_inputs": {
            "benchmark_recall": recall,
            "benchmark_precision": precision,
            "traceability": round(trace, 3),
            "guardrail_pass_rate": round(guard, 3),
            "knowledge_graph_trace_density": graph_density,
            "sensitivity_volatility_index": volatility,
            "tenant_average_readiness": round(tenant_avg, 1),
        },
        "investor_interpretation": "A score above 75 supports a controlled pilot narrative; above 85 supports a stronger venture-readiness narrative if official code content and pilots are secured.",
        "recommended_next_milestones": [
            "Run one real IFC pilot with an architecture team.",
            "Replace demo clauses with a licensed/official limited rulepack.",
            "Collect reviewer feedback to quantify false positives and time saved.",
            "Implement persistent project workspaces and authentication.",
        ],
    }
