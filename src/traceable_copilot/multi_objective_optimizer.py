"""Multi-objective design-option optimizer for schematic remediation.

This is deterministic and explainable: it creates simple patches from findings,
evaluates each option through the actual rule engine, and ranks options by risk
reduction, residual P1 risk, change cost, and introduced risk.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .rule_engine import run_checks, summarize_findings


def _risk(summary: dict[str, Any]) -> float:
    return float(summary.get("total_risk_score", 0) or 0)


def _find_room(design: dict[str, Any], room_id: str) -> dict[str, Any] | None:
    for room in design.get("rooms", []):
        if str(room.get("id")) == str(room_id):
            return room
    return None


def _find_door(design: dict[str, Any], door_id: str) -> dict[str, Any] | None:
    for door in design.get("doors", []):
        if str(door.get("id")) == str(door_id):
            return door
    return None


def generate_candidate_patches(design: dict[str, Any], findings: list[dict[str, Any]], limit: int = 12) -> list[dict[str, Any]]:
    patches = []
    for finding in findings:
        element = finding.get("element") or {}
        element_type = element.get("type")
        element_id = element.get("id")
        rule_id = str(finding.get("rule_id"))
        check_type = str(finding.get("check_type"))
        required = finding.get("required_value")
        if element_type == "room" and ("AREA" in rule_id or check_type == "min_room_area") and required is not None:
            patches.append({
                "id": f"patch-area-{element_id}",
                "description": f"Increase area of {element_id} to required threshold plus 10% schematic buffer.",
                "cost_points": 4,
                "operations": [{"op": "set", "path": ["rooms", element_id, "area_m2"], "value": round(float(required) * 1.1, 3)}],
            })
        if element_type == "room" and ("WIDTH" in rule_id or check_type == "min_room_width") and required is not None:
            patches.append({
                "id": f"patch-room-width-{element_id}",
                "description": f"Increase width of {element_id} to required threshold plus 5% buffer.",
                "cost_points": 3,
                "operations": [{"op": "set", "path": ["rooms", element_id, "width_m"], "value": round(float(required) * 1.05, 3)}],
            })
        if element_type == "door" and ("DOOR" in rule_id or "door_width" in check_type) and required is not None:
            patches.append({
                "id": f"patch-door-width-{element_id}",
                "description": f"Widen door {element_id} to required threshold plus 5% buffer.",
                "cost_points": 2,
                "operations": [{"op": "set", "path": ["doors", element_id, "width_m"], "value": round(float(required) * 1.05, 3)}],
            })
        if element_type == "project" and ("EXIT_COUNT" in rule_id or check_type == "min_exit_count_by_occupancy"):
            patches.append({
                "id": "patch-add-third-exit",
                "description": "Add a schematic additional exit connected to main corridor.",
                "cost_points": 8,
                "operations": [
                    {"op": "append", "path": ["exits"], "value": {"id": "EXIT-C", "capacity_people": 50, "serves": ["CORR-1"]}},
                    {"op": "append", "path": ["adjacency"], "value": {"from": "CORR-1", "to": "EXIT-C", "distance_m": 16.0}},
                    {"op": "append", "path": ["doors"], "value": {"id": "D-EXIT-C", "width_m": 1.0, "connects": ["CORR-1", "EXIT-C"], "is_egress": True}},
                ],
            })
    unique = {}
    for patch in patches:
        unique.setdefault(patch["id"], patch)
    return list(unique.values())[:limit]


def _apply_operation(design: dict[str, Any], operation: dict[str, Any]) -> None:
    path = operation.get("path", [])
    if operation.get("op") == "append":
        key = path[0]
        design.setdefault(key, []).append(deepcopy(operation.get("value")))
        return
    if operation.get("op") == "set" and len(path) == 3:
        collection, element_id, field = path
        target = _find_room(design, element_id) if collection == "rooms" else _find_door(design, element_id) if collection == "doors" else None
        if target is not None:
            target[field] = operation.get("value")


def apply_patch(design: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    candidate = deepcopy(design)
    candidate.setdefault("project", {})["name"] = f"{candidate.get('project', {}).get('name', 'design')} / {patch.get('id')}"
    for op in patch.get("operations", []):
        _apply_operation(candidate, op)
    return candidate


def optimize_design_options(design: dict[str, Any], rules: list[dict[str, Any]], occupancy_profile: dict[str, Any] | None = None, max_options: int = 8) -> dict[str, Any]:
    base_findings = run_checks(design, rules, occupancy_profile=occupancy_profile)
    base_summary = summarize_findings(base_findings)
    base_risk = _risk(base_summary)
    patches = generate_candidate_patches(design, base_findings, limit=max_options)
    options = []
    for patch in patches:
        candidate = apply_patch(design, patch)
        findings = run_checks(candidate, rules, occupancy_profile=occupancy_profile)
        summary = summarize_findings(findings)
        risk = _risk(summary)
        resolved = max(0, len(base_findings) - len(findings))
        score = round((base_risk - risk) - 4.0 * float(patch.get("cost_points", 0)) - 12.0 * int(summary.get("by_priority", {}).get("P1", 0)), 3)
        options.append({
            "option_id": patch["id"],
            "description": patch["description"],
            "cost_points": patch["cost_points"],
            "operations": patch["operations"],
            "before_risk": round(base_risk, 3),
            "after_risk": round(risk, 3),
            "risk_reduction": round(base_risk - risk, 3),
            "resolved_finding_count_estimate": resolved,
            "residual_p1_count": int(summary.get("by_priority", {}).get("P1", 0)),
            "residual_finding_count": len(findings),
            "optimization_score": score,
        })
    options.sort(key=lambda x: (-x["optimization_score"], -x["risk_reduction"], x["cost_points"]))
    return {
        "optimizer_version": "v0.13-multi-objective-design-option-optimizer",
        "base_summary": base_summary,
        "candidate_patch_count": len(patches),
        "ranked_options": options,
        "recommended_option": options[0] if options else None,
        "decision_policy": "maximize risk reduction, penalize high cost and residual P1 findings; deterministic and explainable, not generative design magic",
    }
