"""Scenario/risk-twin simulation for design-risk optimization.

This module is intentionally deterministic: it applies explicit design patches,
re-runs the rule engine, and compares risk deltas. It turns the prototype from a
single-review checker into a decision-support workflow for design alternatives.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .remediation import enrich_with_remediation
from .retrieval import ClauseRetriever
from .rule_engine import run_checks, summarize_findings


def _element_id(finding: dict[str, Any]) -> str:
    element = finding.get("element") or {}
    return str(element.get("id", ""))


def _rule_element_key(finding: dict[str, Any]) -> tuple[str, str]:
    return (str(finding.get("rule_id", "")), _element_id(finding))


def _find_match(items: list[dict[str, Any]], match: dict[str, Any]) -> dict[str, Any] | None:
    for item in items:
        ok = True
        for key, value in match.items():
            if item.get(key) != value:
                ok = False
                break
        if ok:
            return item
    return None


def apply_patch(design: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Apply a single declarative scenario patch and return the mutated design.

    Supported operations are deliberately simple and explainable:
    - set_project_field
    - set_setback
    - set_collection_field
    - append_to_collection
    - remove_from_collection
    """
    operation = patch.get("op")
    if operation == "set_project_field":
        design.setdefault("project", {})[str(patch["field"])] = patch.get("value")
    elif operation == "set_setback":
        design.setdefault("setbacks", {})[str(patch["side"])] = patch.get("value")
    elif operation == "set_collection_field":
        collection = design.setdefault(str(patch["collection"]), [])
        target = _find_match(collection, patch.get("match", {}))
        if target is not None:
            target[str(patch["field"])] = patch.get("value")
    elif operation == "append_to_collection":
        design.setdefault(str(patch["collection"]), []).append(deepcopy(patch.get("value", {})))
    elif operation == "remove_from_collection":
        collection_name = str(patch["collection"])
        match = patch.get("match", {})
        design[collection_name] = [item for item in design.get(collection_name, []) if _find_match([item], match) is None]
    else:
        design.setdefault("scenario_patch_warnings", []).append({"unsupported_operation": operation, "patch": patch})
    return design


def apply_scenario(design: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(design)
    for patch in scenario.get("patches", []):
        apply_patch(out, patch)
    out.setdefault("project", {})["scenario_id"] = scenario.get("scenario_id")
    out.setdefault("project", {})["scenario_name"] = scenario.get("name")
    return out


def _review_design(design: dict[str, Any], rules: list[dict[str, Any]], clauses: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None) -> dict[str, Any]:
    retriever = ClauseRetriever(clauses)
    findings = enrich_with_remediation([retriever.attach_clause(f) for f in run_checks(design, rules, occupancy_profile)])
    return {"summary": summarize_findings(findings), "findings": findings}


def simulate_scenarios(
    *,
    design: dict[str, Any],
    rules: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
    scenarios: list[dict[str, Any]],
    occupancy_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a deterministic risk-twin analysis over multiple design alternatives."""
    baseline = _review_design(design, rules, clauses, occupancy_profile)
    baseline_total = float(baseline["summary"].get("total_risk_score", 0) or 0)
    baseline_keys = {_rule_element_key(f) for f in baseline["findings"]}

    scenario_results: list[dict[str, Any]] = []
    for scenario in scenarios:
        revised_design = apply_scenario(design, scenario)
        reviewed = _review_design(revised_design, rules, clauses, occupancy_profile)
        after_total = float(reviewed["summary"].get("total_risk_score", 0) or 0)
        after_keys = {_rule_element_key(f) for f in reviewed["findings"]}
        resolved = sorted([{"rule_id": r, "element_id": e} for r, e in baseline_keys - after_keys], key=lambda x: (x["rule_id"], x["element_id"]))
        introduced = sorted([{"rule_id": r, "element_id": e} for r, e in after_keys - baseline_keys], key=lambda x: (x["rule_id"], x["element_id"]))
        scenario_results.append({
            "scenario_id": scenario.get("scenario_id"),
            "name": scenario.get("name"),
            "strategic_intent": scenario.get("strategic_intent"),
            "estimated_design_effort": scenario.get("estimated_design_effort"),
            "commercial_message": scenario.get("commercial_message"),
            "summary": reviewed["summary"],
            "risk_reduction": round(baseline_total - after_total, 1),
            "risk_reduction_percent": round(((baseline_total - after_total) / baseline_total * 100), 1) if baseline_total else 0,
            "resolved_findings": resolved,
            "introduced_findings": introduced,
            "residual_p1_count": reviewed["summary"].get("by_priority", {}).get("P1", 0),
        })

    ranked = sorted(scenario_results, key=lambda s: (-float(s.get("risk_reduction", 0)), float(s.get("residual_p1_count", 99))))
    return {
        "analysis_type": "deterministic_design_risk_twin",
        "baseline_summary": baseline["summary"],
        "scenario_count": len(scenario_results),
        "scenarios": ranked,
        "recommended_scenario": ranked[0] if ranked else None,
        "decision_note": "Recommendation is based on maximum deterministic risk reduction, then lowest residual P1 count. It is not a legal compliance certification.",
    }
