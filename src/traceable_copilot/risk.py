"""Risk scoring helpers for the incubator-grade prototype.

The product positioning is not "legal certification". It is a ranked design-risk
radar. These helpers convert deterministic findings into a prioritized backlog
that architects can review during schematic design.
"""

from __future__ import annotations

from typing import Any

SEVERITY_BASE = {
    "fail": 100,
    "warning": 45,
    "info": 15,
    "pass": 0,
}


def evidence_confidence(finding: dict[str, Any]) -> float:
    """Estimate confidence from evidence completeness.

    A missing measurement creates a real design risk, but it should be presented
    as a lower-confidence data gap rather than as an absolute violation.
    """
    if finding.get("measured_value") is None:
        return 0.45
    evidence = finding.get("evidence") or {}
    if evidence.get("computed_from") == "egress_graph":
        return 0.82
    if evidence.get("source") == "explicit_input":
        return 0.9
    return 0.75


def score_finding(finding: dict[str, Any], rule: dict[str, Any] | None = None) -> dict[str, Any]:
    enriched = dict(finding)
    status = str(enriched.get("status", "info")).lower()
    base = SEVERITY_BASE.get(status, 15)
    risk_weight = float((rule or {}).get("risk_weight", enriched.get("risk_weight", 1.0)) or 1.0)
    confidence = float(enriched.get("confidence") or evidence_confidence(enriched))
    score = round(min(100.0, base * risk_weight * confidence), 1)
    enriched["confidence"] = round(confidence, 2)
    enriched["risk_score"] = score
    if score >= 75:
        priority = "P1"
    elif score >= 45:
        priority = "P2"
    elif score >= 20:
        priority = "P3"
    else:
        priority = "P4"
    enriched["priority"] = priority
    return enriched


def portfolio_summary(findings: list[dict[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, int] = {"fail": 0, "warning": 0, "info": 0}
    by_priority: dict[str, int] = {"P1": 0, "P2": 0, "P3": 0, "P4": 0}
    max_score = 0.0
    total_score = 0.0
    for finding in findings:
        status = str(finding.get("status", "info")).lower()
        by_status[status] = by_status.get(status, 0) + 1
        priority = str(finding.get("priority", "P4"))
        by_priority[priority] = by_priority.get(priority, 0) + 1
        score = float(finding.get("risk_score", 0.0) or 0.0)
        max_score = max(max_score, score)
        total_score += score
    return {
        **by_status,
        "by_priority": by_priority,
        "finding_count": len(findings),
        "max_risk_score": round(max_score, 1),
        "total_risk_score": round(total_score, 1),
    }
