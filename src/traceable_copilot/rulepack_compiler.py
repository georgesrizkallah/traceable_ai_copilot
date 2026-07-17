"""Rulepack compiler and static analyzer for CodeTrace AI v0.7.

The compiler translates a high-level compliance policy DSL into the same executable
rule shape used by the deterministic engine. In this prototype it produces a safe
preview and static-analysis report instead of replacing the shipped demo rules.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def _compiled_rule(policy: dict[str, Any]) -> dict[str, Any]:
    return {
        "rule_id": policy["policy_id"].replace("POL-", "CMP-"),
        "name": policy.get("title"),
        "check_type": policy.get("check_type"),
        "applies_to": policy.get("applies_to", {}),
        "threshold": policy.get("threshold"),
        "unit": policy.get("unit"),
        "severity": policy.get("severity", "warning"),
        "clause_reference": policy.get("clause_reference"),
        "rationale": policy.get("rationale"),
        "risk_weight": policy.get("risk_weight", 1.0),
        "suggested_actions": policy.get("suggested_actions", []),
        "compiled_from": policy.get("policy_id"),
    }


def compile_rulepack_dsl(dsl: dict[str, Any], existing_rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    policies = dsl.get("policies", [])
    compiled = []
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    required = {"policy_id", "title", "check_type", "clause_reference", "rationale"}
    seen_ids: set[str] = set()
    signatures: defaultdict[tuple[str, str, str], list[str]] = defaultdict(list)

    for policy in policies:
        missing = sorted(required - set(policy))
        pid = str(policy.get("policy_id", "unknown"))
        if missing:
            errors.append({"policy_id": pid, "type": "missing_required_fields", "fields": missing})
            continue
        if pid in seen_ids:
            errors.append({"policy_id": pid, "type": "duplicate_policy_id"})
            continue
        seen_ids.add(pid)
        rule = _compiled_rule(policy)
        compiled.append(rule)
        applies_to = policy.get("applies_to", {})
        scope_key = str(applies_to.get("room_use") or applies_to.get("is_egress") or applies_to.get("scope") or "global")
        signatures[(str(policy.get("check_type")), scope_key, str(policy.get("unit")))] .append(pid)
        if policy.get("severity") == "fail" and float(policy.get("risk_weight", 1) or 1) < 0.8:
            warnings.append({"policy_id": pid, "type": "low_risk_weight_for_fail_rule", "message": "Fail rules usually need a higher risk weight."})
        if policy.get("threshold") is None and str(policy.get("check_type", "")).startswith(("min_", "max_")):
            warnings.append({"policy_id": pid, "type": "threshold_missing", "message": "Threshold-based check has no threshold."})

    for signature, ids in signatures.items():
        if len(ids) > 1:
            warnings.append({"type": "possible_rule_overlap", "signature": list(signature), "policy_ids": ids})

    existing_ids = {r.get("rule_id") for r in existing_rules or []}
    compiled_ids = {r.get("rule_id") for r in compiled}
    id_collisions = sorted(existing_ids & compiled_ids)
    for rid in id_collisions:
        errors.append({"rule_id": rid, "type": "compiled_rule_id_collides_with_existing_rule"})

    status = "compiled_clean" if not errors else "compiled_with_errors"
    return {
        "compiler_version": "rulepack-compiler-v0.7",
        "dsl_version": dsl.get("dsl_version", "unknown"),
        "status": status,
        "policy_count": len(policies),
        "compiled_rule_count": len(compiled),
        "errors": errors,
        "warnings": warnings,
        "coverage_by_check_type": dict(Counter(r.get("check_type") for r in compiled)),
        "compiled_preview": compiled,
        "next_step": "After expert review, merge compiled rules into a jurisdiction pack and run benchmark/regression tests.",
    }
