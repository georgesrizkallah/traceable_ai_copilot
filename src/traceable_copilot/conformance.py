"""Traceability conformance scoring.

This module checks whether generated findings are enterprise-auditable. It does
not decide compliance. It evaluates whether every issue can be trusted,
reproduced, triaged, and defended in a professional workflow.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

REQUIRED_FINDING_FIELDS = [
    "finding_id",
    "status",
    "rule_id",
    "rule_name",
    "check_type",
    "clause_reference",
    "element",
    "message",
    "risk_score",
    "priority",
    "confidence",
    "evidence_hash",
    "suggested_actions",
    "remediation",
]

REQUIRED_MANIFEST_FIELDS = [
    "review_id",
    "engine_version",
    "input_hashes",
]


def _missing(obj: dict[str, Any], fields: list[str]) -> list[str]:
    return [f for f in fields if f not in obj or obj.get(f) in (None, "", [], {})]


def score_traceability(result: dict[str, Any]) -> dict[str, Any]:
    """Return a traceability/readiness score for a single review result."""
    findings = result.get("findings", [])
    manifest = result.get("review_manifest", {})
    gaps: list[dict[str, Any]] = []
    passed = 0
    total = 0

    for field in REQUIRED_MANIFEST_FIELDS:
        total += 1
        if field in manifest and manifest.get(field) not in (None, "", [], {}):
            passed += 1
        else:
            gaps.append({"scope": "review_manifest", "field": field, "severity": "high"})

    for finding in findings:
        missing_fields = _missing(finding, REQUIRED_FINDING_FIELDS)
        for field in REQUIRED_FINDING_FIELDS:
            total += 1
            if field not in missing_fields:
                passed += 1
        for field in missing_fields:
            gaps.append({
                "scope": "finding",
                "finding_id": finding.get("finding_id"),
                "field": field,
                "severity": "high" if field in {"rule_id", "clause_reference", "evidence_hash"} else "medium",
            })
        clause = finding.get("clause") or {}
        total += 1
        if clause.get("reference") and clause.get("text"):
            passed += 1
        else:
            gaps.append({
                "scope": "finding_clause",
                "finding_id": finding.get("finding_id"),
                "field": "retrieved_clause_evidence",
                "severity": "high",
            })

    score = 100.0 if total == 0 else round((passed / total) * 100, 1)
    return {
        "traceability_score": score,
        "checks_passed": passed,
        "checks_total": total,
        "gap_count": len(gaps),
        "gaps": gaps[:50],
    }


def portfolio_conformance(results_by_case: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rows = []
    severity_counter = Counter()
    for name, result in results_by_case.items():
        if name.startswith("_"):
            continue
        scored = score_traceability(result)
        rows.append({"case": name, **scored})
        for gap in scored.get("gaps", []):
            severity_counter[str(gap.get("severity", "unknown"))] += 1
    avg = round(sum(r["traceability_score"] for r in rows) / len(rows), 1) if rows else 100.0
    return {
        "portfolio_traceability_score": avg,
        "case_count": len(rows),
        "gap_severity_counts": dict(severity_counter),
        "lowest_scoring_cases": sorted(rows, key=lambda r: r["traceability_score"])[:5],
        "all_cases": rows,
    }
