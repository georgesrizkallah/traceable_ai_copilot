"""Rulepack lifecycle and jurisdiction expansion planning.

A commercial compliance product needs more than a rules.json file. It needs
versioning, source licensing, reviewer approval, deprecation, tenant rollout, and
a roadmap for jurisdiction packs. This module produces a structured operating
plan from the current demo rulepack.
"""

from __future__ import annotations

from typing import Any


def build_rulepack_lifecycle_plan(rules: list[dict[str, Any]], clauses: list[dict[str, Any]]) -> dict[str, Any]:
    clause_refs = {c.get("reference") or c.get("clause_reference") for c in clauses}
    by_check_type: dict[str, int] = {}
    missing_clause_refs: list[str] = []
    for rule in rules:
        by_check_type[str(rule.get("check_type"))] = by_check_type.get(str(rule.get("check_type")), 0) + 1
        if rule.get("clause_reference") not in clause_refs:
            missing_clause_refs.append(str(rule.get("rule_id")))
    stages = [
        {"stage": "draft", "owner": "code analyst", "exit_criteria": "rule expressed in machine-readable form with test cases"},
        {"stage": "technical_validation", "owner": "software lead", "exit_criteria": "deterministic checker and regression test pass"},
        {"stage": "professional_review", "owner": "licensed reviewer / code consultant", "exit_criteria": "clause interpretation approved for limited pilot use"},
        {"stage": "pilot_release", "owner": "product", "exit_criteria": "tenant-scoped release with audit logs and human override"},
        {"stage": "commercial_pack", "owner": "company", "exit_criteria": "licensed source terms, support process, liability disclaimer, monitoring"},
    ]
    expansion_packs = [
        {"pack": "Lebanon early-stage schematic pack", "why": "local wedge and AUB pilot relevance", "difficulty": "medium", "dependency": "identify authoritative source and professional reviewer"},
        {"pack": "IBC-lite egress + occupancy pack", "why": "internationally recognizable demo and investor credibility", "difficulty": "high", "dependency": "licensed/official code access and strict clause governance"},
        {"pack": "Accessibility metadata pack", "why": "high customer pain and visible design risk", "difficulty": "medium", "dependency": "clear input requirements for door widths/routes"},
        {"pack": "Fire/life-safety metadata pack", "why": "high-value enterprise risk category", "difficulty": "high", "dependency": "professional review and conservative scope"},
    ]
    return {
        "lifecycle_version": "rulepack-lifecycle-v0.6",
        "rule_count": len(rules),
        "clause_count": len(clauses),
        "implemented_check_type_count": len(by_check_type),
        "coverage_by_check_type": by_check_type,
        "missing_clause_rule_ids": sorted(missing_clause_refs),
        "release_stages": stages,
        "jurisdiction_expansion_candidates": expansion_packs,
        "governance_principle": "Every commercial rule must be source-traceable, versioned, test-covered, reviewer-approved, and tenant-rollout controlled.",
    }
