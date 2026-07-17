"""Jurisdiction/rulepack integration_context model for scale strategy."""

from __future__ import annotations

from typing import Any


def build_rulepack_integration_context(jurisdiction_matrix: dict[str, Any], lifecycle_plan: dict[str, Any]) -> dict[str, Any]:
    packs = jurisdiction_matrix.get("packs", [])
    stages = lifecycle_plan.get("stages", []) if isinstance(lifecycle_plan, dict) else []
    catalog = []
    for pack in packs:
        status = pack.get("status")
        if status == "demo":
            commercial_state = "internal_demo_only"
        elif status == "discovery":
            commercial_state = "customer_discovery_candidate"
        elif status == "licensing_required":
            commercial_state = "blocked_until_content_rights_and_expert_review"
        else:
            commercial_state = "roadmap"
        current = float(pack.get("current_rule_count", 0) or 0)
        target = float(pack.get("rule_count_target", 1) or 1)
        catalog.append({
            "pack_id": pack.get("pack_id"),
            "status": status,
            "commercial_state": commercial_state,
            "legal_use": pack.get("legal_use"),
            "rule_coverage_progress": round(current / target, 3) if target else 0,
            "rule_count_target": pack.get("rule_count_target"),
            "current_rule_count": pack.get("current_rule_count"),
            "next_milestone": "secure official source + code expert validation" if status == "licensing_required" else "pilot feedback + benchmark expansion",
        })
    return {
        "marketplace_version": "rulepack-integration_context-v0.7",
        "catalog": catalog,
        "lifecycle_stage_count": len(stages),
        "revenue_logic": {
            "core_platform": "subscription by organization / seats / project volume",
            "rulepack_addons": "jurisdiction and discipline-specific paid modules after validation",
            "expert_network": "paid professional review and rulepack certification partners",
        },
        "moat": [
            "validated rulepacks",
            "BIM metadata normalization data",
            "reviewer feedback loop",
            "audit graph and evidence manifests",
            "scenario/risk twin outputs tied to design decisions",
        ],
    }
