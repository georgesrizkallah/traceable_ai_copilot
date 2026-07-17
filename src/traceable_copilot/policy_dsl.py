"""Rulepack normalization into a small policy-as-code representation."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def infer_element_scope(rule: dict[str, Any]) -> str:
    check = str(rule.get("check_type", ""))
    if "door" in check:
        return "door"
    if "room" in check or "occupancy" in check:
        return "room"
    if "corridor" in check:
        return "corridor"
    if "egress" in check or "exit" in check:
        return "egress_system"
    if "setback" in check:
        return "site"
    if "project" in check:
        return "project"
    return "unknown"


def normalize_rule_to_policy(rule: dict[str, Any]) -> dict[str, Any]:
    return {
        "policy_id": rule.get("rule_id"),
        "name": rule.get("name"),
        "scope": infer_element_scope(rule),
        "trigger": rule.get("applies_to", {}),
        "assertion": {
            "check_type": rule.get("check_type"),
            "operator": rule.get("operator", rule.get("comparison", "configured_by_handler")),
            "threshold": rule.get("threshold", rule.get("required_fields")),
            "unit": rule.get("unit"),
        },
        "evidence_contract": ["measured_value", "required_value", "element", "rule_id", "clause_reference", "evidence_hash"],
        "clause_reference": rule.get("clause_reference"),
        "severity": rule.get("severity"),
    }


def build_policy_coverage_matrix(rules: list[dict[str, Any]]) -> dict[str, Any]:
    policies = [normalize_rule_to_policy(r) for r in rules if r.get("enabled", True)]
    by_scope = Counter(p["scope"] for p in policies)
    by_check_type = Counter(p["assertion"]["check_type"] for p in policies)
    clause_coverage = sum(1 for p in policies if p.get("clause_reference"))
    severity_by_scope: dict[str, Counter] = defaultdict(Counter)
    for p in policies:
        severity_by_scope[p["scope"]][str(p.get("severity", "warning"))] += 1
    return {
        "policy_count": len(policies),
        "clause_reference_coverage_percent": round(clause_coverage / max(len(policies), 1) * 100, 1),
        "by_scope": dict(by_scope),
        "by_check_type": dict(by_check_type),
        "severity_by_scope": {k: dict(v) for k, v in severity_by_scope.items()},
        "normalized_policies": policies,
        "complexity_note": "This normalized layer can later compile to jurisdiction-specific rulepacks, IDS-like constraints, or vendor plugin checks.",
    }
