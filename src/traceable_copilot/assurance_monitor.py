"""Continuous assurance monitor for pilot operations."""

from __future__ import annotations

from typing import Any


def build_continuous_assurance_monitor(*, benchmark: dict[str, Any], conformance: dict[str, Any], guardrails: dict[str, Any], uncertainty: dict[str, Any], procurement: dict[str, Any]) -> dict[str, Any]:
    checks = [
        {"control": "benchmark_recall", "value": benchmark.get("rule_recall", 0), "threshold": 0.90, "unit": "ratio"},
        {"control": "benchmark_precision", "value": benchmark.get("rule_precision", 0), "threshold": 0.85, "unit": "ratio"},
        {"control": "traceability_score", "value": conformance.get("portfolio_traceability_score", 0), "threshold": 95.0, "unit": "score"},
        {"control": "grounding_score", "value": guardrails.get("average_grounding_score", 0), "threshold": 90.0, "unit": "score"},
        {"control": "low_confidence_findings", "value": uncertainty.get("low_confidence_count", 0), "threshold": 5, "unit": "max_count", "direction": "lower_is_better"},
        {"control": "deployment_constraints", "value": procurement.get("overall_score", 0), "threshold": 80.0, "unit": "score"},
    ]
    failed = []
    for c in checks:
        value = float(c.get("value", 0) or 0)
        threshold = float(c.get("threshold", 0) or 0)
        passed = value <= threshold if c.get("direction") == "lower_is_better" else value >= threshold
        c["passed"] = passed
        if not passed:
            failed.append(c)
    return {
        "monitor": "continuous_assurance_monitor_v0.8",
        "status": "healthy_for_controlled_pilot" if not failed else "requires_review_before_next_pilot",
        "failed_control_count": len(failed),
        "checks": checks,
        "escalation_policy": {
            "P1_findings": "human reviewer required before release",
            "failed_grounding": "block AI explanation and show deterministic evidence only",
            "failed_traceability": "do not export client report until manifest is complete",
            "expired_waiver": "reopen issue and request reviewer decision",
        },
    }
