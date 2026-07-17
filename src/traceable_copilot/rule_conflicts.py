"""v0.11 static rulepack conflict and redundancy analysis."""

from __future__ import annotations

import json
from typing import Any


def analyze_rule_conflicts(rules: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for rule in rules:
        groups.setdefault(_rule_scope_key(rule), []).append(rule)
    overlaps = []
    contradictions = []
    redundancies = []
    for scope_key, scoped_rules in sorted(groups.items()):
        if len(scoped_rules) <= 1:
            continue
        overlaps.append({
            "scope_key": scope_key,
            "rule_ids": sorted(str(r.get("rule_id")) for r in scoped_rules),
            "check_type": scoped_rules[0].get("check_type"),
        })
        thresholds = sorted({str(r.get("threshold")) for r in scoped_rules if r.get("threshold") is not None})
        severities = sorted({str(r.get("severity")) for r in scoped_rules if r.get("severity") is not None})
        if len(thresholds) > 1:
            contradictions.append({
                "scope_key": scope_key,
                "issue": "multiple_thresholds_same_scope",
                "thresholds": thresholds,
                "rule_ids": sorted(str(r.get("rule_id")) for r in scoped_rules),
            })
        if len(thresholds) == 1 and len(severities) == 1:
            redundancies.append({
                "scope_key": scope_key,
                "issue": "potential_duplicate_rule",
                "rule_ids": sorted(str(r.get("rule_id")) for r in scoped_rules),
            })
    id_counts: dict[str, int] = {}
    for rule in rules:
        rid = str(rule.get("rule_id"))
        id_counts[rid] = id_counts.get(rid, 0) + 1
    duplicate_ids = sorted(rid for rid, count in id_counts.items() if count > 1)
    issue_count = len(contradictions) + len(duplicate_ids)
    return {
        "analysis_version": "v0.11-rulepack-static-conflict-analysis",
        "rule_count": len(rules),
        "overlap_count": len(overlaps),
        "contradiction_count": len(contradictions),
        "duplicate_id_count": len(duplicate_ids),
        "redundancy_count": len(redundancies),
        "static_analysis_status": "pass" if issue_count == 0 else "requires_rule_author_review",
        "duplicate_rule_ids": duplicate_ids,
        "overlaps": overlaps[:25],
        "contradictions": contradictions,
        "potential_redundancies": redundancies[:25],
    }


def _rule_scope_key(rule: dict[str, Any]) -> str:
    applies = rule.get("applies_to", {}) or {}
    normalized_applies = json.dumps(applies, sort_keys=True, separators=(",", ":"))
    return f"{rule.get('check_type')}::{normalized_applies}"
