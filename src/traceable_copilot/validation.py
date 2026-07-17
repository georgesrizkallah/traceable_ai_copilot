"""Rule-pack and design-case validation for scalable deployment."""

from __future__ import annotations

from collections import Counter
from typing import Any

REQUIRED_RULE_FIELDS = {"rule_id", "name", "check_type", "severity", "clause_reference", "rationale", "suggested_actions"}
SUPPORTED_SEVERITIES = {"info", "warning", "fail"}


def validate_rulepack(rules: list[dict[str, Any]], clauses: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    ids = [str(r.get("rule_id", "")) for r in rules]
    duplicate_ids = [rid for rid, count in Counter(ids).items() if rid and count > 1]
    clause_refs = {c.get("clause_reference") for c in (clauses or [])}
    for rid in duplicate_ids:
        issues.append({"level": "error", "rule_id": rid, "message": "Duplicate rule_id found."})
    for rule in rules:
        rid = str(rule.get("rule_id", "UNKNOWN"))
        missing = sorted(REQUIRED_RULE_FIELDS - set(rule.keys()))
        if missing:
            issues.append({"level": "error", "rule_id": rid, "message": f"Missing required fields: {', '.join(missing)}"})
        if str(rule.get("severity", "")).lower() not in SUPPORTED_SEVERITIES:
            issues.append({"level": "error", "rule_id": rid, "message": "Severity must be one of info, warning, fail."})
        if rule.get("check_type") in {"min_room_area", "min_room_width", "min_door_width", "max_travel_distance", "min_corridor_width", "max_dead_end_corridor", "exit_separation_ratio", "accessible_door_width"} and rule.get("threshold") is None:
            issues.append({"level": "warning", "rule_id": rid, "message": "Threshold-based rule has no threshold."})
        if clauses is not None and rule.get("clause_reference") not in clause_refs:
            issues.append({"level": "warning", "rule_id": rid, "message": "No matching clause-bank entry for clause_reference."})
        if not rule.get("suggested_actions"):
            issues.append({"level": "warning", "rule_id": rid, "message": "Rule has no suggested actions."})
    categories = Counter(str(r.get("rule_id", "")).split("-")[0] for r in rules)
    return {
        "rule_count": len(rules),
        "clause_count": len(clauses or []),
        "categories": dict(sorted(categories.items())),
        "error_count": sum(1 for i in issues if i["level"] == "error"),
        "warning_count": sum(1 for i in issues if i["level"] == "warning"),
        "passed": not any(i["level"] == "error" for i in issues),
        "issues": issues,
    }


def validate_design_case(design: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    project = design.get("project", {})
    for field in ["name", "building_type", "jurisdiction", "code_profile", "design_stage"]:
        if not project.get(field):
            issues.append({"level": "warning", "path": f"project.{field}", "message": "Recommended project metadata is missing."})
    room_ids = [str(r.get("id", "")) for r in design.get("rooms", [])]
    door_ids = {str(d.get("id")) for d in design.get("doors", []) if d.get("id")}
    for rid, count in Counter(room_ids).items():
        if rid and count > 1:
            issues.append({"level": "error", "path": "rooms", "message": f"Duplicate room id: {rid}"})
    for room in design.get("rooms", []):
        for door_ref in room.get("doors", []) or []:
            if str(door_ref) not in door_ids:
                issues.append({"level": "warning", "path": f"rooms[{room.get('id')}].doors", "message": f"Door reference {door_ref} does not exist."})
    return {"passed": not any(i["level"] == "error" for i in issues), "issue_count": len(issues), "issues": issues}
