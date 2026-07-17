"""Semantic design and risk diffing for v0.8."""

from __future__ import annotations

from typing import Any


def _index(items: list[dict[str, Any]], key: str = "id") -> dict[str, dict[str, Any]]:
    return {str(x.get(key)): x for x in items if x.get(key) is not None}


def _finding_key(f: dict[str, Any]) -> str:
    element = f.get("element") or {}
    return f"{f.get('rule_id')}::{element.get('type')}::{element.get('id')}"


def compare_design_semantics(baseline_design: dict[str, Any], revised_design: dict[str, Any], baseline_review: dict[str, Any], revised_review: dict[str, Any]) -> dict[str, Any]:
    changes: list[dict[str, Any]] = []
    for entity in ["rooms", "doors", "corridors", "egress_paths", "exits"]:
        b = _index(baseline_design.get(entity, []) or [])
        r = _index(revised_design.get(entity, []) or [])
        for item_id in sorted(set(b) - set(r)):
            changes.append({"entity": entity, "id": item_id, "change_type": "removed"})
        for item_id in sorted(set(r) - set(b)):
            changes.append({"entity": entity, "id": item_id, "change_type": "added"})
        for item_id in sorted(set(b) & set(r)):
            deltas = {}
            for field in sorted(set(b[item_id]) | set(r[item_id])):
                if b[item_id].get(field) != r[item_id].get(field):
                    deltas[field] = {"before": b[item_id].get(field), "after": r[item_id].get(field)}
            if deltas:
                changes.append({"entity": entity, "id": item_id, "change_type": "modified", "field_deltas": deltas})

    before_findings = {_finding_key(f): f for f in baseline_review.get("findings", [])}
    after_findings = {_finding_key(f): f for f in revised_review.get("findings", [])}
    resolved = sorted(set(before_findings) - set(after_findings))
    introduced = sorted(set(after_findings) - set(before_findings))
    persistent = sorted(set(before_findings) & set(after_findings))
    risk_before = float((baseline_review.get("summary") or {}).get("total_risk_score", 0) or 0)
    risk_after = float((revised_review.get("summary") or {}).get("total_risk_score", 0) or 0)
    return {
        "analysis_type": "semantic_design_diff_v0.8",
        "element_change_count": len(changes),
        "element_changes": changes,
        "risk_delta": round(risk_after - risk_before, 1),
        "risk_reduction": round(risk_before - risk_after, 1),
        "resolved_finding_keys": resolved,
        "introduced_finding_keys": introduced,
        "persistent_finding_keys": persistent,
        "resolved_count": len(resolved),
        "introduced_count": len(introduced),
        "persistent_count": len(persistent),
        "reviewer_summary": "Use this file during design coordination to prove which revisions reduced risk and which residual issues still need professional review.",
    }
