"""v0.11 safe trace-query language for review findings.

Supported syntax is deliberately tiny: ``field=value`` terms joined by ``AND``.
Allowed fields: severity, status, priority, rule_id, element_type, element_id,
case_name.  This gives demos and tests a deterministic way to query evidence.
"""

from __future__ import annotations

from typing import Any

ALLOWED_FIELDS = {"severity", "status", "priority", "rule_id", "element_type", "element_id", "case_name"}


class TraceQueryError(ValueError):
    pass


def parse_trace_query(query: str) -> list[tuple[str, str]]:
    if not query or not query.strip():
        return []
    parts = [p.strip() for p in query.split("AND")]
    filters = []
    for part in parts:
        if "=" not in part:
            raise TraceQueryError(f"Invalid trace query term: {part!r}")
        field, value = [x.strip() for x in part.split("=", 1)]
        if field not in ALLOWED_FIELDS:
            raise TraceQueryError(f"Unsupported trace query field: {field}")
        filters.append((field, value))
    return filters


def query_findings(results: dict[str, Any], query: str, *, limit: int = 50) -> dict[str, Any]:
    filters = parse_trace_query(query)
    matches = []
    for case_name, result in sorted((k, v) for k, v in results.items() if not str(k).startswith("_")):
        for finding in result.get("findings", []):
            record = _flatten_finding(case_name, finding)
            if all(str(record.get(field)) == value for field, value in filters):
                matches.append(record)
    return {
        "query_version": "v0.11-trace-query",
        "query": query,
        "filters": [{"field": f, "value": v} for f, v in filters],
        "match_count": len(matches),
        "matches": matches[:limit],
        "truncated": len(matches) > limit,
    }


def build_trace_query_demo(results: dict[str, Any]) -> dict[str, Any]:
    queries = [
        "priority=P1",
        "severity=fail AND priority=P1",
        "element_type=room",
        "rule_id=EGRESS-001",
    ]
    return {
        "demo_version": "v0.11-queryable-review-evidence",
        "queries": [query_findings(results, q, limit=10) for q in queries],
        "supported_fields": sorted(ALLOWED_FIELDS),
        "safety_model": "No arbitrary code execution; equality filters only; allow-listed fields.",
    }


def _flatten_finding(case_name: str, finding: dict[str, Any]) -> dict[str, Any]:
    element = finding.get("element", {}) or {}
    return {
        "case_name": case_name,
        "finding_id": finding.get("finding_id"),
        "rule_id": finding.get("rule_id"),
        "severity": finding.get("severity"),
        "status": finding.get("status"),
        "priority": finding.get("priority"),
        "risk_score": finding.get("risk_score"),
        "element_type": element.get("type"),
        "element_id": element.get("id"),
        "evidence_hash": finding.get("evidence_hash"),
        "message": finding.get("message"),
    }
