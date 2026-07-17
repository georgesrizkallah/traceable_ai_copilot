"""Pareto-style design option optimizer for risk twin outputs."""

from __future__ import annotations

from typing import Any


def build_design_option_optimizer(*, scenario_twin: dict[str, Any], baseline_risk: float | None = None) -> dict[str, Any]:
    scenarios = scenario_twin.get("scenarios", []) if isinstance(scenario_twin, dict) else []
    rows: list[dict[str, Any]] = []
    if baseline_risk is None:
        baseline_risk = float(
            scenario_twin.get("baseline", {}).get("total_risk_score", 0)
            or scenario_twin.get("baseline_summary", {}).get("total_risk_score", 0)
            or scenario_twin.get("baseline_total_risk_score", 0)
            or 0
        )
    for s in scenarios:
        name = str(s.get("scenario") or s.get("name") or s.get("scenario_id") or "unknown")
        risk_after = float(
            s.get("after_total_risk_score", 0)
            or s.get("total_risk_score", 0)
            or s.get("scenario_total_risk_score", 0)
            or s.get("summary", {}).get("total_risk_score", 0)
            or 0
        )
        risk_reduction = float(s.get("risk_reduction", baseline_risk - risk_after) or 0)
        introduced = int(s.get("introduced_findings", s.get("introduced_finding_count", 0)) or 0)
        effort = float(s.get("estimated_effort_points", s.get("effort_points", 5 + introduced)) or (5 + introduced))
        p1 = int(s.get("residual_p1_count", s.get("p1_count", 0)) or 0)
        score = round((risk_reduction * 1.25) - effort * 4 - introduced * 12 - p1 * 25, 1)
        rows.append({
            "scenario": name,
            "risk_after": round(risk_after, 1),
            "risk_reduction": round(risk_reduction, 1),
            "introduced_findings": introduced,
            "estimated_effort_points": effort,
            "residual_p1_count": p1,
            "option_score": score,
            "decision": "preferred" if score > 100 and p1 == 0 else "review" if score > 0 else "not_recommended",
        })
    rows.sort(key=lambda r: r["option_score"], reverse=True)
    return {
        "optimizer_version": "design-option-optimizer-v0.9",
        "baseline_risk_score": round(float(baseline_risk or 0), 1),
        "evaluated_option_count": len(rows),
        "recommended_option": rows[0] if rows else None,
        "pareto_frontier_note": "Prototype scoring balances risk reduction, effort, introduced issues, and residual P1 risk; production should use firm-specific cost weights.",
        "options_ranked": rows,
    }
