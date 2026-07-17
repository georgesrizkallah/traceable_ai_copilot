"""Portfolio analytics for pilot programs and SaaS dashboards."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def aggregate_portfolio(results_by_case: dict[str, dict[str, Any]]) -> dict[str, Any]:
    status = Counter()
    priority = Counter()
    check_types = Counter()
    top_cases: list[dict[str, Any]] = []
    for name, result in results_by_case.items():
        if name.startswith("_"):
            continue
        summary = result.get("summary", {})
        top_cases.append({
            "case": name,
            "total_risk_score": summary.get("total_risk_score", 0),
            "max_risk_score": summary.get("max_risk_score", 0),
            "findings": summary.get("finding_count", len(result.get("findings", []))),
        })
        for f in result.get("findings", []):
            status[str(f.get("status", "info"))] += 1
            priority[str(f.get("priority", "P4"))] += 1
            check_types[str(f.get("check_type", "unknown"))] += 1
    top_cases.sort(key=lambda r: (float(r["total_risk_score"] or 0), float(r["max_risk_score"] or 0)), reverse=True)
    return {
        "project_count": len([k for k in results_by_case if not k.startswith("_")]),
        "finding_status_counts": dict(status),
        "priority_counts": dict(priority),
        "top_check_types": check_types.most_common(10),
        "highest_risk_cases": top_cases[:5],
    }
