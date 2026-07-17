"""Threshold/boundary analysis for deterministic findings."""

from __future__ import annotations

from typing import Any


def _to_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def analyze_threshold_boundaries(results: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        for finding in result.get("findings", []):
            measured = _to_float(finding.get("measured_value"))
            required = _to_float(finding.get("required_value"))
            if measured is None or required is None or required == 0:
                margin = None
                margin_ratio = None
                band = "missing_or_non_numeric"
            else:
                margin = measured - required
                margin_ratio = margin / abs(required)
                if abs(margin_ratio) <= 0.05:
                    band = "borderline_within_5_percent"
                elif margin_ratio < 0:
                    band = "clear_violation"
                else:
                    band = "clear_pass_or_over_requirement"
            rows.append({
                "case": case_name,
                "finding_id": finding.get("finding_id"),
                "rule_id": finding.get("rule_id"),
                "element_id": (finding.get("element") or {}).get("id"),
                "status": finding.get("status"),
                "priority": finding.get("priority"),
                "measured": measured,
                "required": required,
                "margin": round(margin, 4) if margin is not None else None,
                "margin_ratio": round(margin_ratio, 4) if margin_ratio is not None else None,
                "boundary_band": band,
            })
    bands: dict[str, int] = {}
    for row in rows:
        bands[row["boundary_band"]] = bands.get(row["boundary_band"], 0) + 1
    borderline = [r for r in rows if r["boundary_band"] == "borderline_within_5_percent"]
    return {"analysis_version": "v0.13-threshold-boundary-analysis", "finding_count_analyzed": len(rows), "band_counts": bands, "borderline_count": len(borderline), "borderline_findings": borderline[:25], "use_in_final_report": "Use this to show that the engine distinguishes hard failures from schematic borderline risks."}
