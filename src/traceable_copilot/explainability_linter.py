"""v0.12 explainability and remediation-output linter."""

from __future__ import annotations

from typing import Any

REQUIRED_FINDING_FIELDS = ["message", "rule_id", "clause", "evidence", "evidence_hash", "risk_score", "priority"]


def lint_finding_explainability(finding: dict[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    for field in REQUIRED_FINDING_FIELDS:
        if not finding.get(field):
            issues.append(f"missing_{field}")
    if finding.get("measured_value") is not None and str(finding.get("measured_value"))[:4] not in str(finding.get("message", "")):
        issues.append("message_may_not_reference_measured_value")
    if finding.get("required_value") is not None and str(finding.get("required_value"))[:4] not in str(finding.get("message", "")):
        issues.append("message_may_not_reference_required_value")
    remediation = finding.get("remediation") or finding.get("suggested_actions") or []
    if not remediation:
        issues.append("missing_remediation")
    return {
        "finding_id": finding.get("finding_id"),
        "rule_id": finding.get("rule_id"),
        "priority": finding.get("priority"),
        "issue_count": len(issues),
        "issues": issues,
        "passed": len([i for i in issues if not i.startswith("message_may")]) == 0,
    }


def build_explainability_lint_report(results: dict[str, Any]) -> dict[str, Any]:
    records = []
    for name, result in sorted(results.items()):
        if name.startswith("_"):
            continue
        for finding in result.get("findings", []) or []:
            record = lint_finding_explainability(finding)
            record["review_key"] = name
            records.append(record)
    hard_failures = [r for r in records if not r.get("passed")]
    advisory = [r for r in records if r.get("passed") and r.get("issue_count", 0) > 0]
    pass_rate = round((len(records) - len(hard_failures)) / max(1, len(records)), 3)
    return {
        "artifact": "explainability_linter",
        "finding_count": len(records),
        "hard_failure_count": len(hard_failures),
        "advisory_count": len(advisory),
        "pass_rate": pass_rate,
        "sample_hard_failures": hard_failures[:10],
        "sample_advisories": advisory[:10],
        "status": "explainability_contract_ready" if pass_rate >= 0.95 else "explainability_needs_work",
    }
