"""Board/investor dashboard synthesis for benchmark and pilot outputs."""

from __future__ import annotations

from typing import Any


def build_executive_dashboard(
    *,
    portfolio: dict[str, Any],
    benchmark: dict[str, Any] | None = None,
    conformance: dict[str, Any] | None = None,
    roi: dict[str, Any] | None = None,
) -> dict[str, Any]:
    benchmark = benchmark or {}
    conformance = conformance or {}
    roi = roi or {}
    return {
        "product_name": "CodeTrace AI",
        "stage": "Incubator-ready technical prototype",
        "north_star_metric": "Traceable risk findings resolved before permit/submission review",
        "technical_kpis": {
            "benchmark_recall": benchmark.get("rule_recall"),
            "benchmark_precision": benchmark.get("rule_precision"),
            "portfolio_traceability_score": conformance.get("portfolio_traceability_score"),
            "projects_in_benchmark": portfolio.get("project_count"),
            "highest_risk_cases": portfolio.get("highest_risk_cases", [])[:3],
            "top_check_types": portfolio.get("top_check_types", [])[:5],
        },
        "commercial_kpis": {
            "estimated_monthly_hours_saved": (roi.get("outputs") or {}).get("monthly_hours_saved"),
            "gross_monthly_value_usd": (roi.get("outputs") or {}).get("gross_monthly_value_usd"),
            "roi_multiple_before_intangibles": (roi.get("outputs") or {}).get("roi_multiple_before_intangibles"),
            "estimated_payback_days": (roi.get("outputs") or {}).get("estimated_payback_days"),
        },
        "incubator_story": [
            "AEC teams lose time repeatedly checking schematic drawings against rule-based constraints.",
            "Generic chatbots can cite code text, but they do not reliably bind clauses to project elements and evidence.",
            "CodeTrace AI turns BIM/design data into auditable findings with rule IDs, evidence hashes, priorities, and remediation steps.",
            "The first wedge is early-stage risk review, then expansion to jurisdiction-specific rulepacks and BIM platform integrations.",
        ],
        "next_milestones": [
            "Secure one official/licensed rulepack subset.",
            "Run 2-3 pilots with architecture/engineering offices.",
            "Integrate with IFC/Revit export workflow.",
            "Measure review-time reduction and issue-catch rate on real projects.",
        ],
    }
