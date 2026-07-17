"""System-of-record event ledger blueprint for v0.8."""

from __future__ import annotations

from typing import Any


def build_event_ledger(results: dict[str, Any]) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        manifest = result.get("review_manifest") or {}
        events.append({
            "event_type": "review_completed",
            "case": case_name,
            "review_id": manifest.get("review_id"),
            "design_sha256": (manifest.get("input_hashes") or {}).get("design_sha256"),
            "finding_count": len(result.get("findings", [])),
            "total_risk_score": (result.get("summary") or {}).get("total_risk_score", 0),
        })
        for f in result.get("findings", []):
            element = f.get("element") or {}
            events.append({
                "event_type": "finding_opened",
                "case": case_name,
                "review_id": manifest.get("review_id"),
                "rule_id": f.get("rule_id"),
                "element_type": element.get("type"),
                "element_id": element.get("id"),
                "priority": f.get("priority"),
                "risk_score": f.get("risk_score"),
                "evidence_hash": f.get("evidence_hash"),
            })
    high_value_events = [e for e in events if e.get("event_type") == "finding_opened" and e.get("priority") in {"P1", "P2"}]
    return {
        "ledger": "system_of_record_event_ledger_v0.8",
        "event_count": len(events),
        "high_value_event_count": len(high_value_events),
        "event_types": sorted({e["event_type"] for e in events}),
        "events": events,
        "future_storage_model": "append-only event table with tenant_id, project_id, review_id, event_type, payload_json, created_at, actor, and signature",
    }
