"""Traceability and audit-ledger helpers."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_short(data: Any, length: int = 16) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()[:length]


def attach_trace_metadata(findings: list[dict[str, Any]], design: dict[str, Any], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    design_hash = sha256_short(design)
    rules_hash = sha256_short(rules)
    generated_at = datetime.now(timezone.utc).isoformat()
    out: list[dict[str, Any]] = []
    for finding in findings:
        enriched = dict(finding)
        trace_payload = {
            "rule_id": finding.get("rule_id"),
            "element": finding.get("element"),
            "measured_value": finding.get("measured_value"),
            "required_value": finding.get("required_value"),
            "evidence": finding.get("evidence", {}),
        }
        enriched["evidence_hash"] = sha256_short(trace_payload)
        enriched["trace"] = {
            "design_hash": design_hash,
            "rules_hash": rules_hash,
            "evidence_hash": enriched["evidence_hash"],
            "generated_at": generated_at,
        }
        out.append(enriched)
    return out
