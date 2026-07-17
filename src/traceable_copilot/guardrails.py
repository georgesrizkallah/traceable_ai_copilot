"""AI/citation guardrail checks for explainable compliance review.

The system may use RAG or an LLM to phrase explanations, but this module checks
that every exported finding remains grounded in deterministic evidence.
"""

from __future__ import annotations

from typing import Any

REQUIRED_FINDING_FIELDS = [
    "finding_id", "rule_id", "rule_name", "check_type", "clause_reference",
    "element", "message", "evidence", "evidence_hash", "risk_score", "priority",
]


def audit_finding(finding: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in REQUIRED_FINDING_FIELDS if not finding.get(field)]
    clause = finding.get("clause") or {}
    has_clause_evidence = bool(clause.get("reference") and clause.get("text"))
    has_structured_evidence = bool(finding.get("evidence"))
    has_quant = finding.get("measured_value") is not None or finding.get("required_value") is not None
    score = 100
    score -= 12 * len(missing)
    if not has_clause_evidence:
        score -= 20
    if not has_structured_evidence:
        score -= 20
    if not has_quant:
        score -= 10
    score = max(0, score)
    if score >= 90:
        verdict = "release_ready"
    elif score >= 70:
        verdict = "needs_reviewer_check"
    else:
        verdict = "block_ai_explanation"
    return {
        "finding_id": finding.get("finding_id"),
        "rule_id": finding.get("rule_id"),
        "grounding_score": score,
        "verdict": verdict,
        "missing_fields": missing,
        "has_clause_evidence": has_clause_evidence,
        "has_structured_evidence": has_structured_evidence,
        "has_quantitative_context": has_quant,
    }


def build_guardrail_audit(results: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for case_name, result in results.items():
        if case_name.startswith("_"):
            continue
        for finding in result.get("findings", []):
            row = audit_finding(finding)
            row["case_name"] = case_name
            rows.append(row)
    total = len(rows)
    release_ready = sum(1 for r in rows if r["verdict"] == "release_ready")
    blocked = sum(1 for r in rows if r["verdict"] == "block_ai_explanation")
    avg = round(sum(float(r["grounding_score"]) for r in rows) / total, 1) if total else 100.0
    return {
        "guardrail_version": "grounded-ai-audit-v0.6",
        "finding_count": total,
        "average_grounding_score": avg,
        "release_ready_count": release_ready,
        "blocked_ai_explanation_count": blocked,
        "release_ready_ratio": round(release_ready / total, 3) if total else 1.0,
        "policy": {
            "minimum_grounding_score_for_auto_explanation": 90,
            "below_70": "do not allow AI-generated compliance language without human review",
            "legal_position": "design-risk support only; not legal certification",
        },
        "rows": rows,
    }
