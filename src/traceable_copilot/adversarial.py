"""Adversarial and stress evaluation suite.

Creates controlled perturbations to test how robust the prototype is when BIM
metadata is incomplete, room-use labels are ambiguous, or rule thresholds change.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .rule_engine import run_checks, summarize_findings
from .retrieval import ClauseRetriever
from .remediation import enrich_with_remediation


def _perturb_missing_room_area(design: dict[str, Any]) -> dict[str, Any]:
    d = deepcopy(design)
    if d.get("rooms"):
        d["rooms"][0].pop("area_m2", None)
    return d


def _perturb_ambiguous_room_use(design: dict[str, Any]) -> dict[str, Any]:
    d = deepcopy(design)
    if d.get("rooms"):
        d["rooms"][0]["use"] = "creative zone TBD"
    return d


def _perturb_remove_exit(design: dict[str, Any]) -> dict[str, Any]:
    d = deepcopy(design)
    d["exits"] = []
    return d


def _perturb_shrink_doors(design: dict[str, Any]) -> dict[str, Any]:
    d = deepcopy(design)
    for door in d.get("doors", []):
        if isinstance(door.get("width_m"), (int, float)):
            door["width_m"] = round(float(door["width_m"]) * 0.75, 3)
    return d


SCENARIOS = {
    "missing_room_area": _perturb_missing_room_area,
    "ambiguous_room_use": _perturb_ambiguous_room_use,
    "no_exits": _perturb_remove_exit,
    "door_width_degradation": _perturb_shrink_doors,
}


def run_adversarial_suite(
    *,
    base_design: dict[str, Any],
    rules: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
    occupancy_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    retriever = ClauseRetriever(clauses)
    base_findings = enrich_with_remediation([retriever.attach_clause(f) for f in run_checks(base_design, rules, occupancy_profile)])
    base_summary = summarize_findings(base_findings)
    scenario_rows = []
    for name, transform in SCENARIOS.items():
        design = transform(base_design)
        findings = enrich_with_remediation([retriever.attach_clause(f) for f in run_checks(design, rules, occupancy_profile)])
        summary = summarize_findings(findings)
        scenario_rows.append({
            "scenario": name,
            "finding_count": summary.get("finding_count"),
            "p1_count": summary.get("by_priority", {}).get("P1", 0),
            "total_risk_score": summary.get("total_risk_score"),
            "risk_delta_vs_base": round(float(summary.get("total_risk_score", 0)) - float(base_summary.get("total_risk_score", 0)), 1),
            "expected_behavior": "System should surface additional data gaps or higher-risk egress/accessibility findings without hallucinating legal certification.",
        })
    return {
        "suite_version": "adversarial-review-v0.6",
        "base_summary": base_summary,
        "scenario_count": len(scenario_rows),
        "scenarios": scenario_rows,
        "incubator_value": "Shows robustness against messy BIM metadata and supports a credible pilot evaluation plan.",
    }
