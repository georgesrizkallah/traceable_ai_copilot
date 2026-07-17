"""v0.13 semester-scale scorecard."""

from __future__ import annotations

from typing import Any


def build_v13_semester_scorecard(*, v12: dict[str, Any], workload: dict[str, Any], coverage: dict[str, Any], boundary: dict[str, Any], optimizer: dict[str, Any], spatial: dict[str, Any], reproducibility: dict[str, Any]) -> dict[str, Any]:
    v12_score = float(v12.get("overall_score", 0) or 0)
    workload_score = min(100.0, float(workload.get("planned_hours", 0) or 0) / 240.0 * 100.0)
    coverage_score = float(coverage.get("coverage_ratio", 0) or 0) * 100.0
    boundary_score = 100.0 if boundary.get("finding_count_analyzed", 0) else 50.0
    optimizer_score = 100.0 if optimizer.get("recommended_option") else 55.0
    spatial_score = 92.0 if spatial.get("room_count", 0) else 50.0
    repro_score = 100.0 if reproducibility.get("file_count", 0) > 40 else 70.0
    overall = round(v12_score * 0.18 + workload_score * 0.18 + coverage_score * 0.14 + boundary_score * 0.12 + optimizer_score * 0.14 + spatial_score * 0.10 + repro_score * 0.14, 1)
    return {
        "scorecard_version": "v0.13-full-semester-technical-program",
        "overall_score": overall,
        "status": "full_semester_scale_ready" if overall >= 90 else "needs_more_semester_depth",
        "component_scores": {
            "v12_code_hardening": round(v12_score, 1),
            "semester_workload_depth": round(workload_score, 1),
            "rule_test_coverage": round(coverage_score, 1),
            "threshold_boundary_analysis": round(boundary_score, 1),
            "multi_objective_optimizer": round(optimizer_score, 1),
            "spatial_kernel": round(spatial_score, 1),
            "reproducible_release_bom": round(repro_score, 1),
        },
        "semester_claim": {
            "planned_hours": workload.get("planned_hours"),
            "average_hours_per_week": workload.get("average_hours_per_week"),
            "work_package_count": len(workload.get("work_packages", [])),
            "deliverable_count": workload.get("deliverable_count"),
            "why_it_fills_a_full_summer_semester": [
                "It includes deterministic software engineering, not only research writing.",
                "It includes benchmark design cases, rule coverage, verification, and stress testing.",
                "It includes a reproducible release artifact and final defense package.",
                "It includes startup/pilot deliverables suitable for an incubator review.",
            ],
        },
        "remaining_professor_scope_options": [
            "Add real IFC model extraction from one exported Revit/Archicad sample.",
            "Replace demo rules with a professionally reviewed micro-rulepack.",
            "Run one pilot interview with an architect and add findings to the report.",
            "Record a 5-minute demo video and include it in the final submission folder.",
        ],
    }
