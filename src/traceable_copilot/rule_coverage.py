"""Rule-test coverage analytics for the benchmark suite."""

from __future__ import annotations

from typing import Any


def build_rule_coverage_matrix(results: dict[str, Any], rules: list[dict[str, Any]]) -> dict[str, Any]:
    case_items = {k: v for k, v in results.items() if not k.startswith("_")}
    rule_index = {str(r.get("rule_id")): r for r in rules}
    matrix = []
    covered_rule_ids: set[str] = set()
    for rule_id, rule in rule_index.items():
        row = {"rule_id": rule_id, "check_type": rule.get("check_type"), "name": rule.get("name"), "cases_triggered": [], "finding_count": 0, "max_priority": None}
        priorities = []
        for case_name, result in case_items.items():
            hits = [f for f in result.get("findings", []) if f.get("rule_id") == rule_id]
            if hits:
                row["cases_triggered"].append(case_name)
                row["finding_count"] += len(hits)
                covered_rule_ids.add(rule_id)
                priorities.extend(str(f.get("priority", "P4")) for f in hits)
        if priorities:
            row["max_priority"] = sorted(priorities)[0]
        matrix.append(row)
    dead_rules = [r for r in rule_index if r not in covered_rule_ids]
    total_rules = len(rule_index)
    coverage = len(covered_rule_ids) / total_rules if total_rules else 0.0
    by_check_type: dict[str, dict[str, Any]] = {}
    for row in matrix:
        key = str(row.get("check_type"))
        bucket = by_check_type.setdefault(key, {"rule_count": 0, "covered_count": 0, "finding_count": 0})
        bucket["rule_count"] += 1
        bucket["finding_count"] += int(row["finding_count"])
        if row["finding_count"]:
            bucket["covered_count"] += 1
    for bucket in by_check_type.values():
        bucket["coverage_ratio"] = round(bucket["covered_count"] / max(bucket["rule_count"], 1), 3)
    return {
        "coverage_version": "v0.13-rule-test-coverage",
        "case_count": len(case_items),
        "rule_count": total_rules,
        "covered_rule_count": len(covered_rule_ids),
        "coverage_ratio": round(coverage, 3),
        "dead_rules": dead_rules,
        "coverage_by_check_type": by_check_type,
        "matrix": matrix,
        "recommendations": [
            "Add at least one benchmark case for each dead rule." if dead_rules else "All rules are triggered by at least one benchmark case.",
            "For every high-risk check type, include compliant, borderline, and failing cases.",
            "Keep benchmark cases small enough that expected findings remain reviewable by a human evaluator.",
        ],
    }
