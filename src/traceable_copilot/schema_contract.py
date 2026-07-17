"""v0.11 API/result contract layer.

This module makes the prototype more production-like without adding external
framework dependencies.  It defines the stable payload surfaces that downstream
clients would rely on: review request, review response, finding, event, and
rulepack validation contracts.  It also audits generated outputs against those
contracts so contract drift becomes visible.
"""

from __future__ import annotations

from typing import Any

REQUIRED_RESULT_KEYS = {"project", "summary", "review_manifest", "findings"}
REQUIRED_FINDING_KEYS = {
    "finding_id",
    "status",
    "severity",
    "rule_id",
    "element",
    "message",
    "evidence",
    "risk_score",
    "priority",
    "evidence_hash",
}


def build_openapi_contract() -> dict[str, Any]:
    """Return a compact OpenAPI-like contract for the intended SaaS API."""
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "CodeTrace AI Review API",
            "version": "0.11.0",
            "description": "Contract-first API for traceable AEC design-risk reviews.",
        },
        "paths": {
            "/v1/reviews": {
                "post": {
                    "summary": "Create a deterministic design-risk review",
                    "operationId": "createReview",
                    "requestBody": {"$ref": "#/components/schemas/ReviewRequest"},
                    "responses": {"200": {"$ref": "#/components/schemas/ReviewResponse"}},
                }
            },
            "/v1/reviews/{review_id}": {
                "get": {
                    "summary": "Read a stored review with audit manifest",
                    "operationId": "getReview",
                    "responses": {"200": {"$ref": "#/components/schemas/ReviewResponse"}},
                }
            },
            "/v1/findings/query": {
                "post": {
                    "summary": "Run a safe trace query over findings",
                    "operationId": "queryFindings",
                    "requestBody": {"$ref": "#/components/schemas/FindingQuery"},
                    "responses": {"200": {"$ref": "#/components/schemas/FindingQueryResponse"}},
                }
            },
            "/v1/rulepacks/validate": {
                "post": {
                    "summary": "Validate a rulepack before release",
                    "operationId": "validateRulepack",
                    "responses": {"200": {"$ref": "#/components/schemas/RulepackValidation"}},
                }
            },
        },
        "components": {
            "schemas": {
                "ReviewRequest": {
                    "type": "object",
                    "required": ["design", "rulepack_id"],
                    "properties": {
                        "design": {"type": "object"},
                        "rulepack_id": {"type": "string"},
                        "mode": {"type": "string", "enum": ["advisory", "pilot", "strict"]},
                    },
                },
                "ReviewResponse": {
                    "type": "object",
                    "required": sorted(REQUIRED_RESULT_KEYS),
                    "properties": {
                        "project": {"type": "object"},
                        "summary": {"type": "object"},
                        "review_manifest": {"type": "object"},
                        "findings": {"type": "array", "items": {"$ref": "#/components/schemas/Finding"}},
                    },
                },
                "Finding": {
                    "type": "object",
                    "required": sorted(REQUIRED_FINDING_KEYS),
                    "properties": {
                        "finding_id": {"type": "string"},
                        "status": {"type": "string"},
                        "severity": {"type": "string"},
                        "priority": {"type": "string", "enum": ["P1", "P2", "P3", "P4"]},
                        "rule_id": {"type": "string"},
                        "element": {"type": "object"},
                        "message": {"type": "string"},
                        "evidence": {"type": "object"},
                        "risk_score": {"type": "number"},
                        "evidence_hash": {"type": "string"},
                    },
                },
                "FindingQuery": {
                    "type": "object",
                    "required": ["query"],
                    "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
                },
                "FindingQueryResponse": {
                    "type": "object",
                    "properties": {"matches": {"type": "array"}, "match_count": {"type": "integer"}},
                },
                "RulepackValidation": {
                    "type": "object",
                    "properties": {"valid": {"type": "boolean"}, "errors": {"type": "array"}},
                },
            }
        },
        "x-codetrace-controls": {
            "llm_decision_policy": "LLMs may explain findings but may not create pass/fail decisions.",
            "traceability_policy": "Every actionable finding must carry structured evidence and an evidence hash.",
            "legal_mode": "advisory_only_until_professionally_reviewed_rulepack",
        },
    }


def audit_result_contract(results: dict[str, Any]) -> dict[str, Any]:
    """Audit all generated review results against the v0.11 response contract."""
    cases = {k: v for k, v in results.items() if not str(k).startswith("_")}
    case_audits = []
    total_findings = 0
    contract_findings = 0
    for case_name, result in sorted(cases.items()):
        missing_result_keys = sorted(REQUIRED_RESULT_KEYS - set(result))
        finding_audits = []
        for finding in result.get("findings", []):
            total_findings += 1
            missing = sorted(REQUIRED_FINDING_KEYS - set(finding))
            if not missing:
                contract_findings += 1
            finding_audits.append({
                "finding_id": finding.get("finding_id"),
                "rule_id": finding.get("rule_id"),
                "missing_required_keys": missing,
                "contract_ok": not missing,
            })
        case_audits.append({
            "case_name": case_name,
            "missing_result_keys": missing_result_keys,
            "finding_count": len(result.get("findings", [])),
            "finding_contract_pass_rate": _ratio(sum(1 for f in finding_audits if f["contract_ok"]), len(finding_audits)),
            "contract_ok": not missing_result_keys and all(f["contract_ok"] for f in finding_audits),
            "finding_audits": finding_audits[:10],
        })
    pass_rate = _ratio(contract_findings, total_findings)
    return {
        "contract_version": "v0.11-review-response-contract",
        "case_count": len(case_audits),
        "total_findings": total_findings,
        "contract_findings": contract_findings,
        "finding_contract_pass_rate": pass_rate,
        "case_contract_pass_rate": _ratio(sum(1 for c in case_audits if c["contract_ok"]), len(case_audits)),
        "status": "contract_stable" if pass_rate >= 0.98 else "contract_hardening_required",
        "case_audits": case_audits,
    }


def _ratio(num: int, den: int) -> float:
    return round(num / den, 3) if den else 1.0
