"""v0.11 golden snapshot generation for deterministic regression testing."""

from __future__ import annotations

from typing import Any

from .review_cache import stable_hash

VOLATILE_TOP_LEVEL_KEYS = set()


def normalize_review_result(result: dict[str, Any]) -> dict[str, Any]:
    """Normalize a review result into the minimal stable regression surface."""
    findings = []
    for f in result.get("findings", []):
        findings.append({
            "finding_id": f.get("finding_id"),
            "rule_id": f.get("rule_id"),
            "status": f.get("status"),
            "priority": f.get("priority"),
            "element": f.get("element"),
            "measured_value": f.get("measured_value"),
            "required_value": f.get("required_value"),
            "evidence_hash": f.get("evidence_hash"),
        })
    findings.sort(key=lambda f: (str(f.get("finding_id")), str(f.get("rule_id"))))
    return {
        "project_name": result.get("project", {}).get("name"),
        "summary": {
            "fail": result.get("summary", {}).get("fail", 0),
            "warning": result.get("summary", {}).get("warning", 0),
            "info": result.get("summary", {}).get("info", 0),
            "total_risk_score": result.get("summary", {}).get("total_risk_score", 0),
        },
        "findings": findings,
    }


def build_golden_snapshot_manifest(results: dict[str, Any]) -> dict[str, Any]:
    snapshots = []
    for case_name, result in sorted((k, v) for k, v in results.items() if not str(k).startswith("_")):
        normalized = normalize_review_result(result)
        snapshots.append({
            "case_name": case_name,
            "snapshot_hash": stable_hash(normalized),
            "finding_count": len(normalized["findings"]),
            "risk_score": normalized["summary"]["total_risk_score"],
        })
    return {
        "snapshot_version": "v0.11-golden-review-snapshots",
        "snapshot_count": len(snapshots),
        "suite_hash": stable_hash(snapshots),
        "snapshots": snapshots,
        "ci_gate": {
            "policy": "Any snapshot hash change must be reviewed with an explicit benchmark or rulepack change note.",
            "recommended_threshold": "0 unexpected snapshot changes",
        },
    }


def diff_snapshot_manifests(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    old_map = {s["case_name"]: s["snapshot_hash"] for s in old.get("snapshots", [])}
    new_map = {s["case_name"]: s["snapshot_hash"] for s in new.get("snapshots", [])}
    changed = [case for case, h in new_map.items() if case in old_map and old_map[case] != h]
    added = [case for case in new_map if case not in old_map]
    removed = [case for case in old_map if case not in new_map]
    return {"changed": sorted(changed), "added": sorted(added), "removed": sorted(removed), "suite_changed": old.get("suite_hash") != new.get("suite_hash")}
