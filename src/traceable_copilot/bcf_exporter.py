"""BCF-like issue package exporter for AEC coordination workflows."""

from __future__ import annotations

from typing import Any


def findings_to_bcf_like(findings: list[dict[str, Any]], project: dict[str, Any]) -> dict[str, Any]:
    topics = []
    for idx, f in enumerate(findings, start=1):
        element = f.get("element") or {}
        topics.append({
            "guid": f"BCF-CTR-{idx:04d}",
            "title": f"[{f.get('priority', 'P?')}] {f.get('rule_name', f.get('check_type', 'Finding'))}",
            "topic_type": "code_risk_review",
            "topic_status": "open",
            "priority": f.get("priority"),
            "labels": [f.get("check_type"), f.get("severity"), f.get("rule_id")],
            "reference_links": [f.get("clause_reference")],
            "bim_snippet": {
                "element_type": element.get("type"),
                "element_id": element.get("id"),
                "space_or_system": element.get("name") or element.get("id"),
            },
            "comments": [
                {"author": "CodeTrace AI", "comment": f.get("message"), "role": "automated_reviewer"},
                {"author": "CodeTrace AI", "comment": f"Evidence hash: {f.get('evidence_hash')}", "role": "traceability"},
            ],
        })
    return {
        "format": "bcf_like_coordination_package_v0.8",
        "project": project,
        "topic_count": len(topics),
        "topics": topics,
        "note": "This is a JSON coordination-package preview, not a full BCFzip implementation.",
    }
