"""Uncertainty and margin-of-safety analytics.

Early schematic models are often approximate. This module estimates which issues
are robust, borderline, or highly uncertain by looking at measured-vs-required
margins and evidence confidence. It does not replace deterministic checks; it
adds a pilot-facing confidence lens.
"""

from __future__ import annotations

from typing import Any


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def finding_margin(finding: dict[str, Any]) -> dict[str, Any]:
    measured = _num(finding.get("measured_value"))
    required = _num(finding.get("required_value"))
    confidence = float(finding.get("confidence", 0.5) or 0.5)
    risk = float(finding.get("risk_score", 0) or 0)
    if measured is None or required is None or required == 0:
        return {
            "finding_id": finding.get("finding_id"),
            "rule_id": finding.get("rule_id"),
            "priority": finding.get("priority"),
            "risk_score": risk,
            "confidence": confidence,
            "margin_type": "data_gap_or_non_numeric",
            "margin_percent": None,
            "uncertainty_level": "high" if confidence < 0.7 else "medium",
            "reason": "Numeric margin cannot be computed from available evidence.",
        }
    check = str(finding.get("check_type", ""))
    if check.startswith("max_"):
        margin = (required - measured) / required
    else:
        margin = (measured - required) / required
    abs_margin_pct = abs(margin) * 100
    if confidence < 0.55:
        level = "high"
    elif abs_margin_pct <= 5:
        level = "borderline"
    elif abs_margin_pct <= 15:
        level = "medium"
    else:
        level = "low"
    return {
        "finding_id": finding.get("finding_id"),
        "rule_id": finding.get("rule_id"),
        "priority": finding.get("priority"),
        "risk_score": risk,
        "confidence": confidence,
        "margin_type": "numeric",
        "margin_percent": round(margin * 100, 2),
        "uncertainty_level": level,
        "reason": "Positive margin means measured value is on the safe side for min-rules and under the cap for max-rules; negative margin indicates violation depth.",
    }


def analyze_uncertainty(results: dict[str, Any]) -> dict[str, Any]:
    cases: dict[str, Any] = {}
    total_findings = 0
    high_or_borderline = 0
    for name, result in results.items():
        if name.startswith("_"):
            continue
        rows = [finding_margin(f) for f in result.get("findings", [])]
        total_findings += len(rows)
        risky = [r for r in rows if r.get("uncertainty_level") in {"high", "borderline"}]
        high_or_borderline += len(risky)
        cases[name] = {
            "finding_count": len(rows),
            "high_or_borderline_uncertainty_count": len(risky),
            "uncertainty_rows": rows,
        }
    return {
        "analysis_version": "uncertainty-v0.6",
        "portfolio_finding_count": total_findings,
        "portfolio_high_or_borderline_uncertainty_count": high_or_borderline,
        "portfolio_uncertainty_ratio": round(high_or_borderline / total_findings, 3) if total_findings else 0,
        "cases": cases,
        "pilot_message": "Use uncertainty flags to decide which issues need manual measurement confirmation before client delivery.",
    }
