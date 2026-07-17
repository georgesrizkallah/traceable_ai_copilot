"""Sensitivity and perturbation analysis for schematic design checks."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .retrieval import ClauseRetriever
from .rule_engine import run_checks, summarize_findings
from .remediation import enrich_with_remediation


def _review(design: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None) -> dict[str, Any]:
    retriever = ClauseRetriever(clauses)
    findings = enrich_with_remediation([retriever.attach_clause(f) for f in run_checks(design, rules, occupancy_profile=occupancy_profile)])
    return {"summary": summarize_findings(findings), "findings": findings}


def _scale_numeric_fields(design: dict[str, Any], field: str, factor: float, containers: list[str]) -> dict[str, Any]:
    d = deepcopy(design)
    for container in containers:
        for item in d.get(container, []):
            if isinstance(item.get(field), (int, float)):
                item[field] = round(item[field] * factor, 4)
    return d


def analyze_sensitivity(design: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run deterministic perturbations and identify unstable findings.

    This is useful for early schematic design because dimensions and room uses may
    still change. The output shows whether a case is robustly risky or only risky
    because it sits near a threshold.
    """
    scenarios = {
        "baseline": design,
        "areas_minus_5_percent": _scale_numeric_fields(design, "area_m2", 0.95, ["rooms"]),
        "areas_plus_5_percent": _scale_numeric_fields(design, "area_m2", 1.05, ["rooms"]),
        "door_widths_minus_3_percent": _scale_numeric_fields(design, "width_m", 0.97, ["doors"]),
        "door_widths_plus_3_percent": _scale_numeric_fields(design, "width_m", 1.03, ["doors"]),
        "corridors_minus_5_percent": _scale_numeric_fields(design, "width_m", 0.95, ["corridors"]),
        "corridors_plus_5_percent": _scale_numeric_fields(design, "width_m", 1.05, ["corridors"]),
    }
    scenario_reviews = {name: _review(case, rules, clauses, occupancy_profile) for name, case in scenarios.items()}
    baseline_types = {(f.get("rule_id"), f.get("element", {}).get("id")) for f in scenario_reviews["baseline"]["findings"]}
    volatility = []
    for name, review in scenario_reviews.items():
        if name == "baseline":
            continue
        types = {(f.get("rule_id"), f.get("element", {}).get("id")) for f in review["findings"]}
        resolved = sorted(list(baseline_types - types))
        introduced = sorted(list(types - baseline_types))
        volatility.append({
            "scenario": name,
            "total_risk_score": review["summary"].get("total_risk_score", 0),
            "finding_count": review["summary"].get("finding_count", 0),
            "resolved_from_baseline": resolved,
            "introduced_vs_baseline": introduced,
            "volatility_count": len(resolved) + len(introduced),
        })
    baseline_risk = float(scenario_reviews["baseline"]["summary"].get("total_risk_score", 0) or 0)
    risks = [float(v["total_risk_score"] or 0) for v in volatility]
    max_delta = max([abs(r - baseline_risk) for r in risks] or [0])
    return {
        "analysis_version": "sensitivity-v0.7",
        "base_project": design.get("project", {}).get("name"),
        "baseline_summary": scenario_reviews["baseline"]["summary"],
        "scenario_count": len(scenarios),
        "max_total_risk_delta": round(max_delta, 1),
        "volatility_index": round(max_delta / baseline_risk, 3) if baseline_risk else 0.0,
        "scenario_summaries": volatility,
        "interpretation": "High volatility means the schematic design is close to one or more thresholds and needs human review before decisions are locked.",
    }
